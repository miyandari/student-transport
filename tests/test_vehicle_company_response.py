from app.models.vehicle import Vehicle
from app.schemas.vehicle import VehicleResponse


def test_vehicle_response_includes_company():
    vehicle = Vehicle(id=1, university_id=1, transport_company_id=7, driver_id=None,
                      plate_number="11-345-ب-12", vehicle_type="bus", capacity=20,
                      is_active=True)
    assert VehicleResponse.model_validate(vehicle).transport_company_id == 7
    vehicle.transport_company_id = None
    assert VehicleResponse.model_validate(vehicle).transport_company_id is None
