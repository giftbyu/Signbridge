"""
Contoh Backend FastAPI yang Diperbaiki untuk SignBridge
File ini adalah template/contoh yang bisa digunakan untuk memperbaiki backend Anda

PENTING: Ini bukan file yang langsung bisa dijalankan!
Sesuaikan dengan struktur backend Anda yang sebenarnya.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, validator
from typing import List, Dict
import numpy as np
import cv2
import base64
import tensorflow as tf

app = FastAPI(title="SignBridge API")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Sesuaikan dengan domain frontend Anda
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load Models
try:
    sibi_model = tf.keras.models.load_model('./models/sibi_hybrid_model.keras')
    bisindo_model = tf.keras.models.load_model('./models/bisindo_hybrid_model.keras')
    print("✅ Models loaded successfully")
except Exception as e:
    print(f"❌ Error loading models: {e}")
    sibi_model = None
    bisindo_model = None


# Request/Response Models
class Landmark(BaseModel):
    x: float
    y: float
    z: float
    
    @validator('x', 'y')
    def check_normalized(cls, v):
        """Validasi bahwa koordinat x, y sudah dinormalisasi (0-1)"""
        if not 0 <= v <= 1:
            raise ValueError(f'Coordinate must be normalized (0-1), got {v}')
        return v


class PredictRequest(BaseModel):
    image: str  # Base64 encoded image
    landmarks: List[List[Landmark]]  # Array of hands, each with 21 landmarks
    mode: str  # 'sibi' or 'bisindo'
    
    @validator('mode')
    def validate_mode(cls, v):
        """Validasi mode deteksi"""
        v = v.lower()
        if v not in ['sibi', 'bisindo']:
            raise ValueError(f"Mode must be 'sibi' or 'bisindo', got '{v}'")
        return v
    
    @validator('landmarks')
    def validate_landmarks(cls, v, values):
        """Validasi jumlah tangan dan landmark"""
        # Cek apakah mode sudah ada (mungkin sudah divalidasi sebelumnya)
        if 'mode' not in values:
            return v
        
        mode = values['mode'].lower()
        expected_hands = 1 if mode == 'sibi' else 2
        
        # Validasi jumlah tangan
        if len(v) != expected_hands:
            raise ValueError(
                f"Mode {mode.upper()} requires {expected_hands} hand(s), "
                f"got {len(v)} hand(s)"
            )
        
        # Validasi jumlah landmark per tangan (harus 21)
        for i, hand in enumerate(v):
            if len(hand) != 21:
                raise ValueError(
                    f"Hand {i} must have 21 landmarks, got {len(hand)}"
                )
        
        return v


class PredictResponse(BaseModel):
    prediction: str
    confidence: float
    mode: str
    hands_detected: int


# Helper Functions
def decode_base64_image(base64_string: str) -> np.ndarray:
    """
    Decode base64 image string ke numpy array
    """
    try:
        # Remove data URL prefix if present
        if ',' in base64_string:
            base64_string = base64_string.split(',')[1]
        
        # Decode base64
        img_data = base64.b64decode(base64_string)
        
        # Convert to numpy array
        nparr = np.frombuffer(img_data, np.uint8)
        
        # Decode image
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if img is None:
            raise ValueError("Failed to decode image")
        
        return img
    
    except Exception as e:
        raise ValueError(f"Error decoding image: {str(e)}")


def preprocess_image(image: np.ndarray, target_size=(224, 224)) -> np.ndarray:
    """
    Preprocess image untuk input ke CNN (EfficientNetB0)
    """
    # Resize
    img = cv2.resize(image, target_size)
    
    # Convert BGR to RGB
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    
    # Normalize to [0, 1]
    img = img.astype(np.float32) / 255.0
    
    # Add batch dimension
    img = np.expand_dims(img, axis=0)
    
    return img


def preprocess_landmarks(landmarks: List[List[Landmark]]) -> np.ndarray:
    """
    Preprocess landmarks untuk input ke MLP
    
    Format output: flatten array [x1, y1, z1, x2, y2, z2, ..., x21, y21, z21]
    Untuk 2 tangan (BISINDO): concat keduanya
    """
    landmark_array = []
    
    for hand in landmarks:
        for point in hand:
            landmark_array.extend([point.x, point.y, point.z])
    
    # Convert to numpy array and add batch dimension
    landmark_array = np.array(landmark_array, dtype=np.float32)
    landmark_array = np.expand_dims(landmark_array, axis=0)
    
    return landmark_array


def get_model(mode: str):
    """
    Get model berdasarkan mode
    """
    if mode == 'sibi':
        return sibi_model
    elif mode == 'bisindo':
        return bisindo_model
    else:
        raise ValueError(f"Invalid mode: {mode}")


# API Endpoints
@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "ok",
        "service": "SignBridge API",
        "models": {
            "sibi": sibi_model is not None,
            "bisindo": bisindo_model is not None
        }
    }


@app.post("/predict", response_model=PredictResponse)
async def predict(request: PredictRequest):
    """
    Endpoint untuk prediksi bahasa isyarat
    
    Expected Input:
    {
        "image": "base64_encoded_image_string",
        "landmarks": [
            [
                {"x": 0.5, "y": 0.5, "z": 0.0},
                ... (21 landmarks per hand)
            ]
        ],
        "mode": "sibi" or "bisindo"
    }
    """
    try:
        # Get model
        model = get_model(request.mode)
        
        if model is None:
            raise HTTPException(
                status_code=503,
                detail=f"Model {request.mode.upper()} not available"
            )
        
        # Decode and preprocess image
        image = decode_base64_image(request.image)
        processed_image = preprocess_image(image)
        
        # Preprocess landmarks
        processed_landmarks = preprocess_landmarks(request.landmarks)
        
        # Make prediction
        # NOTE: Sesuaikan dengan struktur model Anda
        # Jika model hybrid Anda menerima 2 input (image + landmarks):
        predictions = model.predict([processed_image, processed_landmarks])
        
        # Get predicted class
        predicted_class = np.argmax(predictions[0])
        confidence = float(predictions[0][predicted_class])
        
        # Map class index to letter
        # SESUAIKAN dengan class mapping Anda
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        predicted_letter = alphabet[predicted_class] if predicted_class < len(alphabet) else '?'
        
        return PredictResponse(
            prediction=predicted_letter,
            confidence=confidence,
            mode=request.mode,
            hands_detected=len(request.landmarks)
        )
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    except Exception as e:
        print(f"❌ Prediction error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@app.get("/health")
async def health_check():
    """
    Detailed health check
    """
    return {
        "status": "healthy",
        "models": {
            "sibi": {
                "loaded": sibi_model is not None,
                "input_shape": str(sibi_model.input_shape) if sibi_model else None
            },
            "bisindo": {
                "loaded": bisindo_model is not None,
                "input_shape": str(bisindo_model.input_shape) if bisindo_model else None
            }
        }
    }


# Error Handlers
@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    """
    Handle validation errors
    """
    return {
        "error": "Validation Error",
        "detail": str(exc),
        "status_code": 400
    }


if __name__ == "__main__":
    import uvicorn
    
    print("🚀 Starting SignBridge API Server...")
    print("📋 Endpoints:")
    print("   • GET  /         - Root")
    print("   • POST /predict  - Prediction")
    print("   • GET  /health   - Health Check")
    print()
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=True  # Set to False in production
    )


"""
CATATAN DEPLOYMENT:

1. Instalasi Dependencies:
   pip install fastapi uvicorn[standard] tensorflow opencv-python numpy pydantic

2. Struktur Folder:
   backend/
   ├── app.py (file ini)
   ├── models/
   │   ├── sibi_hybrid_model.keras
   │   └── bisindo_hybrid_model.keras
   └── requirements.txt

3. Menjalankan Server:
   python -m uvicorn app:app --reload --host 0.0.0.0 --port 8000

4. Testing dengan curl:
   curl -X POST http://localhost:8000/predict \
     -H "Content-Type: application/json" \
     -d '{
       "image": "base64_string_here",
       "landmarks": [[{"x": 0.5, "y": 0.5, "z": 0.0}, ...]],
       "mode": "sibi"
     }'

5. Environment Variables (Opsional):
   export MODEL_PATH="/path/to/models"
   export PORT=8000
   export DEBUG=False

6. Production Deployment:
   - Gunakan gunicorn untuk production
   - Setup nginx sebagai reverse proxy
   - Gunakan HTTPS
   - Rate limiting
   - Request timeout
   
   gunicorn app:app \
     --workers 4 \
     --worker-class uvicorn.workers.UvicornWorker \
     --bind 0.0.0.0:8000 \
     --timeout 60

7. Monitoring & Logging:
   - Tambahkan logging yang proper
   - Monitor inference time
   - Track error rates
   - Setup health check monitoring
"""
