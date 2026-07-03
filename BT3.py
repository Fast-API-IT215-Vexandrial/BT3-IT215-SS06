from datetime import date
from enum import Enum
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field

app = FastAPI(title="API Quản lý lịch sử dụng phòng học")

# --- 1. ĐỊNH NGHĨA ENUMS & MODELS (SCHEMAS) ---

class RoomStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    IN_USE = "IN_USE"
    MAINTENANCE = "MAINTENANCE"

class SlotEnum(str, Enum):
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    EVENING = "EVENING"

# Schemas cho Phòng học
class RoomCreate(BaseModel):
    code: str = Field(..., min_length=1, description="Mã phòng không được rỗng")
    name: str = Field(..., min_length=1, description="Tên phòng không được rỗng")
    capacity: int = Field(..., gt=0, description="Sức chứa phải lớn hơn 0")
    status: RoomStatus = RoomStatus.AVAILABLE

class RoomUpdate(BaseModel):
    code: Optional[str] = Field(None, min_length=1)
    name: Optional[str] = Field(None, min_length=1)
    capacity: Optional[int] = Field(None, gt=0)
    status: Optional[RoomStatus] = None

class RoomResponse(BaseModel):
    id: int
    code: str
    name: str
    capacity: int
    status: RoomStatus

# Schemas cho Đặt lịch
class BookingCreate(BaseModel):
    room_id: int
    class_name: str = Field(..., min_length=1)
    student_count: int = Field(..., gt=0, description="Số lượng học viên phải lớn hơn 0")
    date: date
    slot: SlotEnum

class BookingResponse(BaseModel):
    id: int
    room_id: int
    class_name: str
    student_count: int
    date: date
    slot: SlotEnum


# --- 2. DỮ LIỆU MẪU (IN-MEMORY DATABASE) ---

rooms_db = [
    {"id": 1, "code": "R101", "name": "Room 101", "capacity": 30, "status": RoomStatus.AVAILABLE},
    {"id": 2, "code": "R102", "name": "Room 102", "capacity": 20, "status": RoomStatus.AVAILABLE},
    {"id": 3, "code": "R103", "name": "Room 103", "capacity": 40, "status": RoomStatus.MAINTENANCE}
]

bookings_db = [
    {
        "id": 1,
        "room_id": 1,
        "class_name": "Python Basic",
        "student_count": 25,
        "date": date.fromisoformat("2026-07-01"),
        "slot": SlotEnum.MORNING
    }
]

room_id_counter = 3
booking_id_counter = 1


# --- 3. APIS QUẢN LÝ PHÒNG HỌC (ROOMS) ---

@app.post("/rooms", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(room_data: RoomCreate):
    global room_id_counter
    # Quy tắc: code không được trùng
    for r in rooms_db:
        if r["code"].upper() == room_data.code.upper():
            raise HTTPException(status_code=400, detail="Room code already exists")
    
    room_id_counter += 1
    new_room = {
        "id": room_id_counter,
        "code": room_data.code,
        "name": room_data.name,
        "capacity": room_data.capacity,
        "status": room_data.status
    }
    rooms_db.append(new_room)
    return new_room

@app.get("/rooms", response_model=List[RoomResponse])
def get_rooms(
    keyword: Optional[str] = Query(None, description="Tìm theo code hoặc name"),
    status: Optional[RoomStatus] = Query(None, description="Lọc theo trạng thái"),
    min_capacity: Optional[int] = Query(None, description="Sức chứa tối thiểu", gt=0)
):
    filtered_rooms = rooms_db
    
    # Kết hợp các bộ lọc query params
    if keyword:
        k = keyword.lower()
        filtered_rooms = [r for r in filtered_rooms if k in r["code"].lower() or k in r["name"].lower()]
        
    if status:
        filtered_rooms = [r for r in filtered_rooms if r["status"] == status]
        
    if min_capacity is not None:
        filtered_rooms = [r for r in filtered_rooms if r["capacity"] >= min_capacity]
        
    return filtered_rooms

@app.get("/rooms/{room_id}", response_model=RoomResponse)
def get_room_detail(room_id: int):
    for r in rooms_db:
        if r["id"] == room_id:
            return r
    raise HTTPException(status_code=404, detail="Room not found")

@app.put("/rooms/{room_id}", response_model=RoomResponse)
def update_room(room_id: int, update_data: RoomUpdate):
    room = None
    for r in rooms_db:
        if r["id"] == room_id:
            room = r
            break
            
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
        
    # Nếu cập nhật code, kiểm tra trùng code với phòng khác
    if update_data.code:
        for r in rooms_db:
            if r["id"] != room_id and r["code"].upper() == update_data.code.upper():
                raise HTTPException(status_code=400, detail="Room code already exists")
        room["code"] = update_data.code

    if update_data.name is not None:
        room["name"] = update_data.name
    if update_data.capacity is not None:
        room["capacity"] = update_data.capacity
    if update_data.status is not None:
        room["status"] = update_data.status
        
    return room

@app.delete("/rooms/{room_id}", status_code=status.HTTP_200_OK)
def delete_room(room_id: int):
    global rooms_db
    for idx, r in enumerate(rooms_db):
        if r["id"] == room_id:
            rooms_db.pop(idx)
            return {"message": f"Room {room_id} deleted successfully"}
            
    raise HTTPException(status_code=404, detail="Room not found")


# --- 4. APIS ĐẶT LỊCH PHÒNG HỌC (ROOM BOOKINGS) ---

@app.post("/room-bookings", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(booking_data: BookingCreate):
    global booking_id_counter
    
    # 1. Tìm phòng và kiểm tra room_id tồn tại
    room = None
    for r in rooms_db:
        if r["id"] == booking_data.room_id:
            room = r
            break
            
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
        
    # 2. Kiểm tra trạng thái phòng phải là AVAILABLE
    if room["status"] != RoomStatus.AVAILABLE:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot book room. Current room status is {room['status']}"
        )
        
    # 3. Kiểm tra số lượng học viên vượt quá sức chứa phòng học
    if booking_data.student_count > room["capacity"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Student count ({booking_data.student_count}) exceeds room capacity ({room['capacity']})"
        )
        
    # 4. Kiểm tra trùng lịch (Trùng room_id, date và slot)
    for b in bookings_db:
        if (
            b["room_id"] == booking_data.room_id and 
            b["date"] == booking_data.date and 
            b["slot"] == booking_data.slot
        ):
            raise HTTPException(
                status_code=400, 
                detail="This room is already booked for the selected date and slot"
            )
            
    # Hợp lệ -> Tiến hành lưu đặt phòng
    booking_id_counter += 1
    new_booking = {
        "id": booking_id_counter,
        "room_id": booking_data.room_id,
        "class_name": booking_data.class_name,
        "student_count": booking_data.student_count,
        "date": booking_data.date,
        "slot": booking_data.slot
    }
    bookings_db.append(new_booking)
    return new_booking

@app.get("/room-bookings", response_model=List[BookingResponse])
def get_bookings():
    return bookings_db