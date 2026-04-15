"""Integration tests for the incidents API."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
class TestIncidentsCRUD:
    async def test_create_incident_returns_201(
        self, client: AsyncClient, incident_payload: dict[str, Any]
    ) -> None:
        with (
            patch(
                "incidentiq.services.incident_intake.IncidentIntakeService._enqueue_investigation"
            ),
            patch(
                "incidentiq.services.knowledge_base.KnowledgeBaseService.embed_text",
                return_value=[0.1] * 384,
            ),
        ):
            response = await client.post("/api/v1/incidents/", json=incident_payload)

        assert response.status_code == 201
        data = response.json()
        assert data["title"] == incident_payload["title"]
        assert data["severity"] == "sev1"
        assert data["status"] == "open"
        assert "id" in data

    async def test_create_incident_missing_required_fields(self, client: AsyncClient) -> None:
        response = await client.post("/api/v1/incidents/", json={"title": "oops"})
        assert response.status_code == 422

    async def test_list_incidents_empty(self, client: AsyncClient) -> None:
        response = await client.get("/api/v1/incidents/")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data

    async def test_get_incident_not_found(self, client: AsyncClient) -> None:
        import uuid

        response = await client.get(f"/api/v1/incidents/{uuid.uuid4()}")
        assert response.status_code == 404

    async def test_create_and_retrieve_incident(
        self, client: AsyncClient, incident_payload: dict[str, Any]
    ) -> None:
        with (
            patch(
                "incidentiq.services.incident_intake.IncidentIntakeService._enqueue_investigation"
            ),
            patch(
                "incidentiq.services.knowledge_base.KnowledgeBaseService.embed_text",
                return_value=[0.1] * 384,
            ),
        ):
            create_resp = await client.post("/api/v1/incidents/", json=incident_payload)

        assert create_resp.status_code == 201
        incident_id = create_resp.json()["id"]

        get_resp = await client.get(f"/api/v1/incidents/{incident_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == incident_id

    async def test_update_incident_status(
        self, client: AsyncClient, incident_payload: dict[str, Any]
    ) -> None:
        with (
            patch(
                "incidentiq.services.incident_intake.IncidentIntakeService._enqueue_investigation"
            ),
            patch(
                "incidentiq.services.knowledge_base.KnowledgeBaseService.embed_text",
                return_value=[0.1] * 384,
            ),
        ):
            create_resp = await client.post("/api/v1/incidents/", json=incident_payload)

        incident_id = create_resp.json()["id"]
        patch_resp = await client.patch(
            f"/api/v1/incidents/{incident_id}", json={"status": "investigating"}
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["status"] == "investigating"

    async def test_health_endpoint(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
