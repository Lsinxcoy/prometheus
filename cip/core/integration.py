"""Minerva V2 integration for CIP Hermes v2."""

from typing import Any, Dict, List, Optional
import httpx
import json
import logging
from dataclasses import dataclass
import asyncio


logger = logging.getLogger(__name__)


@dataclass
class MinervaResponse:
    """Response from Minerva V2 API."""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    status_code: int = 200


class MinervaIntegration:
    """Integration with Minerva V2 system."""
    
    def __init__(
        self,
        endpoint: str = "http://localhost:8000",
        api_key: Optional[str] = None,
        timeout: int = 30,
    ):
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.client = httpx.AsyncClient(
            base_url=self.endpoint,
            timeout=self.timeout,
            headers=self._get_headers(),
        )
    
    def _get_headers(self) -> Dict[str, str]:
        """Get HTTP headers for API calls."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers
    
    async def health_check(self) -> MinervaResponse:
        """Check Minerva V2 service health."""
        try:
            response = await self.client.get("/health")
            return MinervaResponse(
                success=response.status_code == 200,
                data=response.json() if response.status_code == 200 else None,
                status_code=response.status_code,
            )
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return MinervaResponse(success=False, error=str(e))
    
    async def send_evolution_data(
        self,
        layer_id: int,
        evolution_data: Dict[str, Any],
    ) -> MinervaResponse:
        """Send evolution data to Minerva V2."""
        payload = {
            "layer_id": layer_id,
            "data": evolution_data,
            "timestamp": __import__("time").time(),
        }
        
        try:
            response = await self.client.post("/api/v1/evolution", json=payload)
            return MinervaResponse(
                success=response.status_code in (200, 201),
                data=response.json() if response.status_code in (200, 201) else None,
                status_code=response.status_code,
            )
        except Exception as e:
            logger.error(f"Failed to send evolution data: {e}")
            return MinervaResponse(success=False, error=str(e))
    
    async def get_evolution_history(
        self,
        layer_id: Optional[int] = None,
        limit: int = 100,
    ) -> MinervaResponse:
        """Get evolution history from Minerva V2."""
        params = {"limit": limit}
        if layer_id is not None:
            params["layer_id"] = layer_id
        
        try:
            response = await self.client.get("/api/v1/evolution/history", params=params)
            return MinervaResponse(
                success=response.status_code == 200,
                data=response.json() if response.status_code == 200 else None,
                status_code=response.status_code,
            )
        except Exception as e:
            logger.error(f"Failed to get evolution history: {e}")
            return MinervaResponse(success=False, error=str(e))
    
    async def sync_state(
        self,
        system_state: Dict[str, Any],
    ) -> MinervaResponse:
        """Synchronize system state with Minerva V2."""
        try:
            response = await self.client.post("/api/v1/state/sync", json=system_state)
            return MinervaResponse(
                success=response.status_code == 200,
                data=response.json() if response.status_code == 200 else None,
                status_code=response.status_code,
            )
        except Exception as e:
            logger.error(f"Failed to sync state: {e}")
            return MinervaResponse(success=False, error=str(e))
    
    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


# Convenience function for quick integration
async def create_minerva_client(
    endpoint: str = "http://localhost:8000",
    api_key: Optional[str] = None,
) -> MinervaIntegration:
    """Create a MinervaIntegration client."""
    return MinervaIntegration(endpoint=endpoint, api_key=api_key)
