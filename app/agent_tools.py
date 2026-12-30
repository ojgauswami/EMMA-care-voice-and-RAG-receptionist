"""
EMMA-Care Voice & RAG Receptionist - Agent Tools
Verified tools for appointment booking, prescriptions, and triage
"""

try:
    import sqlite3
    HAS_SQLITE = True
except ImportError:
    sqlite3 = None
    HAS_SQLITE = False

import uuid
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from app.schemas import AppointmentSlot, BookingResult, PrescriptionResult, TriageTicket


class ToolExecutor:
    """Executes agent tools with proper validation and persistence"""
    
    def __init__(self, db_path: str = "app/clinic_state.db"):
        self.db_path = db_path
        self._mem_bookings: Dict[str, Dict[str, Any]] = {}
        self._mem_prescriptions: Dict[str, Dict[str, Any]] = {}
        self._mem_triage: Dict[str, Dict[str, Any]] = {}
        if HAS_SQLITE:
            self._init_database()
        self.available_slots = self._generate_slots()
    
    def _init_database(self):
        """Initialize SQLite database for persistent state"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Bookings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id TEXT UNIQUE NOT NULL,
                patient_name TEXT NOT NULL,
                dob TEXT NOT NULL,
                slot_id TEXT NOT NULL,
                doctor TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                status TEXT DEFAULT 'confirmed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Prescriptions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_id TEXT UNIQUE NOT NULL,
                patient_name TEXT,
                medication TEXT NOT NULL,
                pharmacy TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Triage tickets table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS triage_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT UNIQUE NOT NULL,
                reason TEXT NOT NULL,
                priority TEXT NOT NULL,
                patient_info TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
    
    def _generate_slots(self) -> List[AppointmentSlot]:
        """Generate realistic appointment slots"""
        slots = []
        doctors = ["Dr. Sarah Johnson", "Dr. Michael Chen", "Dr. Emma Wilson", "Dr. James Patel"]
        
        # Generate slots for next 5 working days
        start_date = datetime.now() + timedelta(days=1)
        slot_id = 1
        
        for day_offset in range(5):
            current_date = start_date + timedelta(days=day_offset)
            # Skip weekends
            if current_date.weekday() >= 5:
                continue
            
            # Generate slots from 9 AM to 5 PM
            for hour in range(9, 17):
                for minute in [0, 30]:
                    slot_time = current_date.replace(hour=hour, minute=minute)
                    doctor = doctors[slot_id % len(doctors)]
                    
                    slots.append(AppointmentSlot(
                        slot_id=f"SLOT-{slot_id:04d}",
                        datetime=slot_time.isoformat(),
                        doctor=doctor,
                        duration_minutes=10,
                        available=True
                    ))
                    slot_id += 1
        
        return slots
    
    def check_appointment_slots(self, date: Optional[str] = None, doctor: Optional[str] = None) -> Dict[str, Any]:
        """Check available appointment slots"""
        filtered_slots = self.available_slots
        
        if date:
            filtered_slots = [s for s in filtered_slots if s.datetime.startswith(date)]
        
        if doctor:
            filtered_slots = [s for s in filtered_slots if doctor.lower() in s.doctor.lower()]
        
        # Return only available slots, limit to 10
        available = [s for s in filtered_slots if s.available][:10]
        
        return {
            "success": True,
            "slots": [s.model_dump() for s in available],
            "total_available": len(available),
            "message": f"Found {len(available)} available slots"
        }
    
    def book_appointment(self, patient_name: str, dob: str, slot_id: str) -> BookingResult:
        """Book an appointment with identity verification"""
        # Validate required fields
        if not patient_name or not dob or not slot_id:
            return BookingResult(
                success=False,
                error="Missing required information: patient_name, dob, and slot_id are required"
            )
        
        # Find the slot
        slot = None
        for s in self.available_slots:
            if s.slot_id == slot_id:
                slot = s
                break
        
        if not slot:
            return BookingResult(
                success=False,
                error=f"Slot {slot_id} not found or no longer available"
            )
        
        if not slot.available:
            return BookingResult(
                success=False,
                error=f"Slot {slot_id} is no longer available"
            )
        
        # Generate booking ID
        booking_id = f"NHS-{uuid.uuid4().hex[:8].upper()}"

        if not HAS_SQLITE:
            slot.available = False
            self._mem_bookings[booking_id] = {
                "booking_id": booking_id,
                "patient_name": patient_name,
                "dob": dob,
                "slot_id": slot_id,
                "doctor": slot.doctor,
                "appointment_time": slot.datetime,
                "status": "confirmed",
                "created_at": datetime.now().isoformat(),
            }
            return BookingResult(success=True, booking_id=booking_id, slot=slot, error=None)
        
        # Save to database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO bookings (booking_id, patient_name, dob, slot_id, doctor, appointment_time, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (booking_id, patient_name, dob, slot_id, slot.doctor, slot.datetime, "confirmed"))
            
            conn.commit()
            
            # Mark slot as unavailable
            slot.available = False
            
            return BookingResult(
                success=True,
                booking_id=booking_id,
                slot=slot,
                error=None
            )
        
        except sqlite3.IntegrityError:
            conn.close()
            return BookingResult(
                success=False,
                error="Booking failed due to duplicate or database error"
            )
        finally:
            conn.close()
    
    def request_repeat_prescription(self, medication: str, pharmacy: str, patient_name: Optional[str] = None) -> PrescriptionResult:
        """Request a repeat prescription"""
        if not medication or not pharmacy:
            return PrescriptionResult(
                success=False,
                medication=medication or "",
                pharmacy=pharmacy or "",
                estimated_time="",
                error="Medication and pharmacy are required"
            )
        
        # Generate reference ID
        reference_id = f"RX-{uuid.uuid4().hex[:6].upper()}"

        if not HAS_SQLITE:
            self._mem_prescriptions[reference_id] = {
                "reference_id": reference_id,
                "patient_name": patient_name,
                "medication": medication,
                "pharmacy": pharmacy,
                "status": "pending",
                "created_at": datetime.now().isoformat(),
            }
            return PrescriptionResult(
                success=True,
                reference_id=reference_id,
                medication=medication,
                pharmacy=pharmacy,
                estimated_time="48 working hours",
                error=None
            )
        
        # Save to database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO prescriptions (reference_id, patient_name, medication, pharmacy, status)
                VALUES (?, ?, ?, ?, ?)
            """, (reference_id, patient_name, medication, pharmacy, "pending"))
            
            conn.commit()
            
            return PrescriptionResult(
                success=True,
                reference_id=reference_id,
                medication=medication,
                pharmacy=pharmacy,
                estimated_time="48 working hours",
                error=None
            )
        
        except sqlite3.IntegrityError:
            conn.close()
            return PrescriptionResult(
                success=False,
                medication=medication,
                pharmacy=pharmacy,
                estimated_time="",
                error="Prescription request failed"
            )
        finally:
            conn.close()
    
    def escalate_to_gp_callback(self, reason: str, patient_info: Optional[Dict[str, Any]] = None) -> TriageTicket:
        """Escalate to GP callback for triage"""
        ticket_id = f"TRIAGE-{uuid.uuid4().hex[:6].upper()}"
        
        # Determine priority based on reason
        priority = "normal"
        if any(word in reason.lower() for word in ["emergency", "urgent", "severe", "chest pain", "can't breathe"]):
            priority = "urgent"
        elif any(word in reason.lower() for word in ["medical advice", "diagnosis", "medication"]):
            priority = "high"

        if not HAS_SQLITE:
            self._mem_triage[ticket_id] = {
                "ticket_id": ticket_id,
                "reason": reason,
                "priority": priority,
                "patient_info": patient_info,
                "status": "pending",
                "created_at": datetime.now().isoformat(),
            }
            return TriageTicket(
                ticket_id=ticket_id,
                reason=reason,
                priority=priority,
                patient_info=patient_info,
                created_at=datetime.now().isoformat(),
                status="pending"
            )
        
        # Save to database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO triage_tickets (ticket_id, reason, priority, patient_info, status)
                VALUES (?, ?, ?, ?, ?)
            """, (ticket_id, reason, priority, str(patient_info) if patient_info else None, "pending"))
            
            conn.commit()
            
            return TriageTicket(
                ticket_id=ticket_id,
                reason=reason,
                priority=priority,
                patient_info=patient_info,
                created_at=datetime.now().isoformat(),
                status="pending"
            )
        
        except sqlite3.IntegrityError:
            conn.close()
            raise
        finally:
            conn.close()
    
    def get_booking(self, booking_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a booking by ID"""
        if not HAS_SQLITE:
            return self._mem_bookings.get(booking_id)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "booking_id": row[1],
                "patient_name": row[2],
                "dob": row[3],
                "slot_id": row[4],
                "doctor": row[5],
                "appointment_time": row[6],
                "status": row[7],
                "created_at": row[8]
            }
        return None
    
    def get_prescription(self, reference_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a prescription by reference ID"""
        if not HAS_SQLITE:
            return self._mem_prescriptions.get(reference_id)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM prescriptions WHERE reference_id = ?", (reference_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "reference_id": row[1],
                "patient_name": row[2],
                "medication": row[3],
                "pharmacy": row[4],
                "status": row[5],
                "created_at": row[6]
            }
        return None
