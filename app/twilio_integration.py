"""
EMMA-Care Voice & RAG Receptionist - Twilio Integration
Optional telephony integration for real phone calls
"""

import os
import json
import asyncio
from typing import Optional, Dict, Any
from fastapi import FastAPI, Request, Response
from fastapi.responses import Response as FastAPIResponse
from twilio.twiml.voice_response import VoiceResponse, Gather
from twilio.rest import Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Twilio configuration
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
TWILIO_ENABLED = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN)

# Initialize Twilio client if credentials are available
if TWILIO_ENABLED:
    twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
else:
    twilio_client = None


class TwilioVoiceHandler:
    """Handles Twilio voice calls and integrates with EMMA AI"""
    
    def __init__(self, app: FastAPI):
        self.app = app
        self.active_calls = {}
    
    def setup_routes(self):
        """Set up Twilio webhook routes"""
        
        @self.app.post("/twilio/voice")
        async def handle_incoming_call(request: Request):
            """Handle incoming Twilio voice call"""
            if not TWILIO_ENABLED:
                return FastAPIResponse(
                    content="<Response><Say>EMMA-Care is not configured for phone calls.</Say></Response>",
                    media_type="text/xml"
                )
            
            # Parse Twilio request
            form_data = await request.form()
            call_sid = form_data.get("CallSid")
            from_number = form_data.get("From")
            to_number = form_data.get("To")
            
            # Store call info
            self.active_calls[call_sid] = {
                "from": from_number,
                "to": to_number,
                "start_time": asyncio.get_event_loop().time()
            }
            
            # Create TwiML response
            response = VoiceResponse()
            
            # Welcome message
            response.say(
                "Hello! You've reached Oakwood NHS GP Surgery. "
                "I'm EMMA, your AI receptionist. "
                "I can help you with appointments, prescriptions, test results, "
                "or clinic information. How can I assist you today?",
                voice="alice"  # Use Alice voice for professional sound
            )
            
            # Gather speech input
            gather = Gather(
                input="speech",
                action="/twilio/speech",
                method="POST",
                timeout=5,
                speech_timeout="auto",
                language="en-GB"
            )
            gather.say("Please speak your request after the tone.")
            response.append(gather)
            
            # If no speech detected, repeat
            response.say("I didn't hear anything. Please try again.")
            response.redirect("/twilio/voice")
            
            return FastAPIResponse(content=str(response), media_type="text/xml")
        
        @self.app.post("/twilio/speech")
        async def handle_speech_input(request: Request):
            """Handle speech input from Twilio"""
            if not TWILIO_ENABLED:
                return FastAPIResponse(
                    content="<Response><Say>Speech processing not available.</Say></Response>",
                    media_type="text/xml"
                )
            
            # Parse Twilio request
            form_data = await request.form()
            call_sid = form_data.get("CallSid")
            speech_result = form_data.get("SpeechResult", "")
            confidence = form_data.get("Confidence", "0")
            
            # Get call info
            call_info = self.active_calls.get(call_sid, {})
            
            # Process through EMMA AI
            try:
                # Import the main processing function
                from app.main import process_turn
                
                # Create request for EMMA
                turn_request = {
                    "message": speech_result,
                    "session_id": f"twilio_{call_sid}",
                    "language": "en-GB"
                }
                
                # Call EMMA processing
                response = await process_turn(turn_request)
                
                # Create TwiML response
                twiml_response = VoiceResponse()
                
                # Speak the response
                twiml_response.say(
                    response["spoken_reply"],
                    voice="alice",
                    language="en-GB"
                )
                
                # Add safety notice for emergencies
                if response.get("urgency") == "emergency_999":
                    twiml_response.say(
                        "Please note: This is a medical emergency. "
                        "Please hang up and call 999 immediately.",
                        voice="alice"
                    )
                
                # Continue conversation
                gather = Gather(
                    input="speech",
                    action="/twilio/speech",
                    method="POST",
                    timeout=5,
                    speech_timeout="auto",
                    language="en-GB"
                )
                gather.say("Is there anything else I can help you with?")
                twiml_response.append(gather)
                
                # If no more input, end call
                twiml_response.say("Thank you for calling Oakwood NHS GP Surgery. Goodbye!")
                twiml_response.hangup()
                
                return FastAPIResponse(content=str(twiml_response), media_type="text/xml")
                
            except Exception as e:
                # Error handling
                error_response = VoiceResponse()
                error_response.say(
                    "I'm sorry, I encountered an error. "
                    "Please call back or visit our website for assistance.",
                    voice="alice"
                )
                error_response.hangup()
                
                return FastAPIResponse(content=str(error_response), media_type="text/xml")
        
        @self.app.post("/twilio/status")
        async def handle_call_status(request: Request):
            """Handle call status updates from Twilio"""
            form_data = await request.form()
            call_sid = form_data.get("CallSid")
            call_status = form_data.get("CallStatus")
            call_duration = form_data.get("CallDuration")
            
            # Clean up call info
            if call_sid in self.active_calls:
                del self.active_calls[call_sid]
            
            return {"status": "ok"}
        
        @self.app.get("/twilio/test")
        async def test_twilio():
            """Test Twilio configuration"""
            if not TWILIO_ENABLED:
                return {
                    "enabled": False,
                    "message": "Twilio not configured. Add TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN to .env"
                }
            
            try:
                # Test API connection
                account = twilio_client.api.accounts(TWILIO_ACCOUNT_SID).fetch()
                
                return {
                    "enabled": True,
                    "account_sid": TWILIO_ACCOUNT_SID,
                    "account_name": account.friendly_name,
                    "phone_number": TWILIO_PHONE_NUMBER,
                    "status": "connected"
                }
            except Exception as e:
                return {
                    "enabled": True,
                    "error": str(e),
                    "status": "error"
                }


def setup_twilio_integration(app: FastAPI):
    """Set up Twilio integration with the FastAPI app"""
    handler = TwilioVoiceHandler(app)
    handler.setup_routes()
    return handler


# For testing without Twilio
def create_mock_twilio_response(message: str) -> str:
    """Create a mock TwiML response for testing"""
    response = VoiceResponse()
    response.say(f"Mock response to: {message}", voice="alice")
    response.hangup()
    return str(response)
