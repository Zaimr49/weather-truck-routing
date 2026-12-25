from datetime import timedelta
from math import isfinite

from django.core.cache import cache
from django.conf import settings
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.geo import haversine
from .services.http import UpstreamError, request_json
from .services.planner import HEATMAP_HOURS, Trip, plan_trip
from .services.weather import FORECAST_DAYS


class FiniteFloatField(serializers.FloatField):
    """Refuses NaN and infinity, which would slip past every comparison."""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not isfinite(value):
            self.fail("invalid")
        return value


class PlaceSerializer(serializers.Serializer):
    lat = FiniteFloatField(min_value=-90, max_value=90)
    lon = FiniteFloatField(min_value=-180, max_value=180)


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    loadLb = FiniteFloatField(min_value=0, max_value=80_000)
    intervalMiles = serializers.ChoiceField(choices=[10, 25, 50])

    def validate_departure(self, value):
        now = timezone.now()
        latest = now + timedelta(days=FORECAST_DAYS - 1) - timedelta(hours=HEATMAP_HOURS)
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure is in the past.")
        if value > latest:
            raise serializers.ValidationError("Departure is too far ahead for a full 48-hour forecast.")
        return value

    def validate(self, data):
        a, b = data["origin"], data["destination"]
        if haversine((a["lat"], a["lon"]), (b["lat"], b["lon"])) < 1:
            raise serializers.ValidationError("Origin and destination are too close together.")
        return data


def _first_message(errors) -> str:
    while isinstance(errors, (dict, list)):
        errors = next(iter(errors.values())) if isinstance(errors, dict) else errors[0]
    return str(errors)


class PlanView(APIView):
    def post(self, request):
        form = PlanSerializer(data=request.data)
        if not form.is_valid():
            return Response({"error": _first_message(form.errors), "fields": form.errors}, status=400)
        data = form.validated_data
        trip = Trip(
            origin=(round(data["origin"]["lat"], 5), round(data["origin"]["lon"], 5)),
            destination=(round(data["destination"]["lat"], 5), round(data["destination"]["lon"], 5)),
            departure=data["departure"],
            load_lb=data["loadLb"],
            interval_mi=data["intervalMiles"],
        )
        try:
            return Response(plan_trip(trip))
        except UpstreamError as error:
            return Response({"error": str(error)}, status=400 if error.status == 400 else 503)


class GeocodeView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "").strip()[:100]
        if len(query) < 3:
            return Response({"places": []})
        key = "geo:" + query.lower().encode().hex()
        places = cache.get(key)
        if places is None:
            try:
                data = request_json("address search", "GET", f"{settings.PHOTON_URL}/api/", params={
                    "q": query, "limit": 8, "lang": "en",
                    "bbox": "-168,14,-52,72",  # North America
                })
            except UpstreamError as error:
                return Response({"error": str(error)}, status=503)
            places, seen = [], set()
            for feature in data["features"]:
                p = feature["properties"]
                street = " ".join(filter(None, [p.get("housenumber"), p.get("street")]))
                parts = [p.get("name") or street, p.get("city"), p.get("state"), p.get("countrycode")]
                label = ", ".join(dict.fromkeys(filter(None, parts)))
                if label and label not in seen:
                    seen.add(label)
                    lon, lat = feature["geometry"]["coordinates"]
                    places.append({"label": label, "lat": lat, "lon": lon})
            places = places[:5]
            cache.set(key, places, 86400)
        return Response({"places": places})
