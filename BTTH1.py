from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Literal, Optional

app = FastAPI()

# --- 1. Dữ liệu mẫu (In-memory Database) ---
carriers = [
    {"id": 1, "code": "GHN", "name": "Giao Hang Nhanh", "max_weight_capacity": 5000, "status": "ACTIVE"},
    {"id": 2, "code": "GHTK", "name": "Giao Hang Tiet Kiem", "max_weight_capacity": 3000, "status": "ACTIVE"},
    {"id": 3, "code": "VTP", "name": "Viettel Post", "max_weight_capacity": 10000, "status": "SUSPENDED"}
]

shipments = [
    {
        "id": 1,
        "carrier_id": 1,
        "order_reference": "ORD-2026-001",
        "total_weight": 4200,
        "dispatch_date": "2026-07-01",
        "shift": "MORNING"
    }
]

# --- 2. Pydantic Models (Validation nâng cao) ---
class CarrierCreate(BaseModel):
    code: str = Field(..., min_length=1)
    name: str = Field(..., min_length=3)  # Yêu cầu tối thiểu 3 ký tự
    max_weight_capacity: int = Field(..., gt=0)
    status: Literal["ACTIVE", "INACTIVE", "SUSPENDED"]

class CarrierUpdate(BaseModel):
    code: str = Field(..., min_length=1)
    name: str = Field(..., min_length=3)
    max_weight_capacity: int = Field(..., gt=0)
    status: Literal["ACTIVE", "INACTIVE", "SUSPENDED"]

class ShipmentCreate(BaseModel):
    carrier_id: int
    order_reference: str = Field(..., min_length=1)
    total_weight: int = Field(..., gt=0)
    dispatch_date: str  # Định dạng YYYY-MM-DD
    shift: Literal["MORNING", "AFTERNOON", "NIGHT"]


# --- 3. API Đối tác vận chuyển (Carriers) ---

@app.post("/carriers", status_code=201)
def add_new_carrier(carrier: CarrierCreate):
    # Kiểm tra trùng lặp mã code (Unique validation)
    for item in carriers:
        if item["code"].upper() == carrier.code.upper():
            raise HTTPException(status_code=400, detail="Code already exists")
            
    new_carrier = carrier.model_dump()
    # Tự động tăng ID dựa trên ID lớn nhất hiện tại
    new_carrier["id"] = max([c["id"] for c in carriers], default=0) + 1
    carriers.append(new_carrier)
    
    return {
        "message": "Thêm thành công",
        "data": new_carrier
    }

@app.get("/carriers")
def get_carriers(
    keyword: Optional[str] = Query(None),
    status: Optional[Literal["ACTIVE", "INACTIVE", "SUSPENDED"]] = Query(None),
    min_weight: Optional[int] = Query(None, gt=0)
):
    filtered_carriers = carriers.copy()
    
    # Lọc theo keyword (không phân biệt hoa/thường trong code hoặc name)
    if keyword:
        keyword_lower = keyword.lower()
        filtered_carriers = [
            c for c in filtered_carriers 
            if keyword_lower in c["code"].lower() or keyword_lower in c["name"].lower()
        ]
        
    # Lọc chính xác theo trạng thái
    if status:
        filtered_carriers = [c for c in filtered_carriers if c["status"] == status]
        
    # Lọc theo năng lực tải trọng tối thiểu
    if min_weight is not None:
        filtered_carriers = [c for c in filtered_carriers if c["max_weight_capacity"] >= min_weight]
        
    return filtered_carriers

@app.get("/carriers/{carrier_id}")
def get_carrier_by_id(carrier_id: int):
    for item in carriers:
        if item["id"] == carrier_id:
            return item
    raise HTTPException(status_code=404, detail="Carrier not found")

@app.put("/carriers/{carrier_id}")
def update_carrier_by_id(carrier_id: int, carrier_data: CarrierUpdate):
    # Tìm kiếm carrier cần cập nhật
    target_carrier = None
    for item in carriers:
        if item["id"] == carrier_id:
            target_carrier = item
            break
            
    if not target_carrier:
        raise HTTPException(status_code=404, detail="Carrier not found")
        
    # Kiểm tra trùng mã code với các đối tác KHÁC
    for item in carriers:
        if item["id"] != carrier_id and item["code"].upper() == carrier_data.code.upper():
            raise HTTPException(status_code=400, detail="Code already exists on another carrier")
            
    # Cập nhật thông tin
    target_carrier["code"] = carrier_data.code
    target_carrier["name"] = carrier_data.name
    target_carrier["max_weight_capacity"] = carrier_data.max_weight_capacity
    target_carrier["status"] = carrier_data.status
    
    return {
        "message": "Successfully",
        "data": target_carrier
    }

@app.delete("/carriers/{carrier_id}")
def del_carrier(carrier_id: int):
    for item in carriers:
        if item["id"] == carrier_id:
            carriers.remove(item)
            return {"message": "Deleted successfully"}
    raise HTTPException(status_code=404, detail="Carrier not found")


# --- 4. API Chuyến giao hàng (Shipments) ---

@app.post("/shipments", status_code=201)
def add_new_shipment(shipment: ShipmentCreate):
    # 1. Kiểm tra carrier_id phải tồn tại hợp lệ
    carrier = None
    for item in carriers:
        if item["id"] == shipment.carrier_id:
            carrier = item
            break
            
    if not carrier:
        raise HTTPException(status_code=400, detail="Carrier ID does not exist")
        
    # 2. Đối tác vận chuyển phải ở trạng thái "ACTIVE"
    if carrier["status"] != "ACTIVE":
        raise HTTPException(status_code=400, detail="Carrier is not active")
        
    # 3. Khối lượng không được vượt quá năng lực vận chuyển tối đa
    if shipment.total_weight > carrier["max_weight_capacity"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Total weight ({shipment.total_weight}) exceeds carrier's max capacity ({carrier['max_weight_capacity']})"
        )
        
    # 4. Kiểm tra trùng lịch điều phối (Cùng ngày và cùng ca làm việc)
    for s in shipments:
        if (s["carrier_id"] == shipment.carrier_id and 
            s["dispatch_date"] == shipment.dispatch_date and 
            s["shift"] == shipment.shift):
            raise HTTPException(
                status_code=400, 
                detail="Carrier is already scheduled for this date and shift"
            )
            
    # Hợp lệ -> Khởi tạo chuyến hàng mới
    new_shipment = shipment.model_dump()
    new_shipment["id"] = max([s["id"] for s in shipments], default=0) + 1
    shipments.append(new_shipment)
    
    return {
        "message": "Khởi tạo chuyến hàng thành công",
        "data": new_shipment
    }

@app.get("/shipments")
def show_shipments():
    return shipments