# Implementasi Perbaikan Object Detection - SignBridge

## 🚀 Quick Fixes (Siap Implementasi)

Berikut adalah kode perbaikan yang dapat langsung diterapkan ke `src/app/page.tsx`.

---

## Fix 1: Reduce Frame Rate untuk Prediksi

**Masalah:** Server menerima 60 request/detik  
**Solusi:** Throttle ke 5 FPS (200ms interval)

### Tambahkan variabel di bagian atas component:

```typescript
export default function HomePage() {
  // ... existing state declarations ...
  
  // ✅ TAMBAHKAN INI
  const lastPredictionTimeRef = useRef(0);
  const PREDICTION_INTERVAL = 200; // 200ms = 5 predictions per second
```

### Update fungsi `visualLoop`:

Cari fungsi `visualLoop` dan ganti dengan:

```typescript
const visualLoop = async () => {
  if (handLandmarkerRef.current && videoRef.current && videoRef.current.readyState === 4) {
    const results = handLandmarkerRef.current.detectForVideo(videoRef.current, performance.now());
    
    if (results.landmarks && results.landmarks.length > 0) {
      drawOnCanvas(results.landmarks);
      
      // ✅ THROTTLE PREDICTIONS
      const now = performance.now();
      if (isDetectingRef.current && (now - lastPredictionTimeRef.current) >= PREDICTION_INTERVAL) {
        lastPredictionTimeRef.current = now;
        await sendToServer(results.landmarks);
      }
    } else {
      const canvas = canvasRef.current;
      if (canvas) {
        const ctx = canvas.getContext('2d');
        if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    }
  }
  requestRef.current = requestAnimationFrame(visualLoop);
};
```

---

## Fix 2: Tingkatkan Image Quality

**Masalah:** JPEG 80% kehilangan detail  
**Solusi:** Gunakan PNG (lossless)

### Update fungsi `sendToServer`:

Cari baris `const imageData = canvas.toDataURL("image/jpeg", 0.8);` dan ganti dengan:

```typescript
const sendToServer = async (landmarks: NormalizedLandmark[][]) => {
  if (!videoRef.current) return;
  const canvas = document.createElement("canvas");
  canvas.width = videoRef.current.videoWidth;
  canvas.height = videoRef.current.videoHeight;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
  
  // ✅ GANTI JPEG dengan PNG atau JPEG 95%
  // Option 1: PNG (lossless, ukuran lebih besar)
  const imageData = canvas.toDataURL("image/png");
  
  // Option 2: JPEG 95% (lebih kecil, quality masih tinggi)
  // const imageData = canvas.toDataURL("image/jpeg", 0.95);
  
  // ... rest of the function
```

---

## Fix 3: Resize Image ke Ukuran Konsisten

**Masalah:** Resolution tidak konsisten  
**Solusi:** Resize ke 224x224 (standard EfficientNetB0)

### Update fungsi `sendToServer`:

```typescript
const sendToServer = async (landmarks: NormalizedLandmark[][]) => {
  if (!videoRef.current) return;
  
  // ✅ RESIZE KE UKURAN KONSISTEN
  const TARGET_WIDTH = 224;
  const TARGET_HEIGHT = 224;
  
  const canvas = document.createElement("canvas");
  canvas.width = TARGET_WIDTH;  // ← Changed
  canvas.height = TARGET_HEIGHT; // ← Changed
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  
  // ✅ DRAW DENGAN SCALING
  ctx.drawImage(
    videoRef.current,
    0, 0, videoRef.current.videoWidth, videoRef.current.videoHeight, // source
    0, 0, TARGET_WIDTH, TARGET_HEIGHT // destination
  );
  
  const imageData = canvas.toDataURL("image/png");
  
  // ... rest of the function
```

---

## Fix 4: Normalisasi Landmarks yang Konsisten

**Masalah:** Landmarks tidak dinormalisasi dengan benar  
**Solusi:** Normalize berdasarkan bounding box

### Tambahkan helper function sebelum component:

```typescript
// ✅ TAMBAHKAN SEBELUM export default function HomePage()
const normalizeLandmarks = (landmarks: NormalizedLandmark[][]) => {
  return landmarks.map(hand => {
    // Get bounding box
    const xs = hand.map(lm => lm.x);
    const ys = hand.map(lm => lm.y);
    const zs = hand.map(lm => lm.z);
    
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const minZ = Math.min(...zs);
    const maxZ = Math.max(...zs);
    
    // Normalize to [0, 1]
    return hand.map(lm => ({
      x: (lm.x - minX) / (maxX - minX || 1),
      y: (lm.y - minY) / (maxY - minY || 1),
      z: (lm.z - minZ) / (maxZ - minZ || 1)
    }));
  });
};

export default function HomePage() {
  // ...
```

### Update pengiriman landmarks di `sendToServer`:

```typescript
const sendToServer = async (landmarks: NormalizedLandmark[][]) => {
  // ... code untuk image ...
  
  // ✅ NORMALIZE LANDMARKS SEBELUM DIKIRIM
  const normalizedLandmarks = normalizeLandmarks(landmarks);
  
  const modeSelect = document.getElementById("detection-mode") as HTMLSelectElement;
  const detectionMode = modeSelect.value.toLowerCase().includes('sibi') ? 'sibi' : 'bisindo';
  
  try {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
    
    const response = await fetch(`${apiUrl}/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ 
        image: imageData, 
        landmarks: normalizedLandmarks, // ← Changed
        mode: detectionMode 
      }),
    });
    // ...
```

---

## Fix 5: Sorting Hands untuk BISINDO

**Masalah:** Urutan tangan tidak konsisten  
**Solusi:** Sort berdasarkan posisi X

### Tambahkan helper function:

```typescript
// ✅ TAMBAHKAN SEBELUM export default function HomePage()
const sortHandsByPosition = (landmarks: NormalizedLandmark[][]) => {
  if (landmarks.length < 2) return landmarks;
  
  // Sort by average X position (left hand first)
  return [...landmarks].sort((handA, handB) => {
    const avgXA = handA.reduce((sum, lm) => sum + lm.x, 0) / handA.length;
    const avgXB = handB.reduce((sum, lm) => sum + lm.x, 0) / handB.length;
    return avgXA - avgXB;
  });
};
```

### Update `sendToServer`:

```typescript
const sendToServer = async (landmarks: NormalizedLandmark[][]) => {
  // ... code untuk image ...
  
  // ✅ SORT HANDS TERLEBIH DAHULU
  const sortedLandmarks = sortHandsByPosition(landmarks);
  const normalizedLandmarks = normalizeLandmarks(sortedLandmarks);
  
  // ... rest of the function
```

---

## Fix 6: Improved Error Handling

**Masalah:** Satu error menghentikan semua detection  
**Solusi:** Retry mechanism

### Tambahkan state untuk retry:

```typescript
export default function HomePage() {
  // ... existing state ...
  
  // ✅ TAMBAHKAN INI
  const retryCountRef = useRef(0);
  const MAX_RETRIES = 3;
```

### Update error handling di `sendToServer`:

```typescript
const sendToServer = async (landmarks: NormalizedLandmark[][]) => {
  // ... code untuk prepare data ...
  
  try {
    // ... fetch request ...
    
    if (!response.ok) throw new Error(`Server error: ${response.statusText}`);
    const result = await response.json();
    
    // ✅ RESET RETRY COUNT ON SUCCESS
    retryCountRef.current = 0;
    
    if (result.prediction && isDetectingRef.current) {
      if (result.prediction === lastPredictionRef.current) {
        predictionCountRef.current += 1;
      } else {
        lastPredictionRef.current = result.prediction;
        predictionCountRef.current = 1;
      }
      if (predictionCountRef.current === PREDICTION_THRESHOLD) {
        setPredictionResult(prev => prev + result.prediction);
      }
    }
  } catch (err) {
    console.error("Failed to send data to server:", err);
    
    // ✅ RETRY MECHANISM
    retryCountRef.current += 1;
    
    if (retryCountRef.current >= MAX_RETRIES) {
      setError("Server tidak dapat dijangkau. Pastikan backend berjalan di " + 
               (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"));
      setIsDetecting(false);
      retryCountRef.current = 0; // Reset for next attempt
    }
    // Jika belum max retries, biarkan retry di frame berikutnya
  }
};
```

---

## Fix 7: Debug Mode untuk Monitoring

**Opsional tapi sangat berguna untuk debugging**

### Tambahkan state untuk debug mode:

```typescript
export default function HomePage() {
  // ... existing state ...
  
  // ✅ TAMBAHKAN INI
  const [isDebugMode, setIsDebugMode] = useState(false);
  const frameCountRef = useRef(0);
  const fpsRef = useRef(0);
  const lastFpsTimeRef = useRef(performance.now());
```

### Tambahkan FPS counter di `visualLoop`:

```typescript
const visualLoop = async () => {
  // ✅ FPS MONITORING
  if (isDebugMode) {
    frameCountRef.current++;
    const now = performance.now();
    if (now - lastFpsTimeRef.current >= 1000) {
      fpsRef.current = frameCountRef.current;
      frameCountRef.current = 0;
      lastFpsTimeRef.current = now;
      console.log(`FPS: ${fpsRef.current}`);
    }
  }
  
  // ... rest of the function
};
```

### Tambahkan debug info di UI:

Tambahkan setelah textarea "Pesan Terdeteksi":

```typescript
{isDebugMode && (
  <div style={{ padding: '10px', backgroundColor: '#f0f0f0', marginTop: '10px', borderRadius: '5px' }}>
    <strong>Debug Info:</strong>
    <div>FPS: {fpsRef.current}</div>
    <div>Retry Count: {retryCountRef.current}</div>
    <div>Last Prediction: {lastPredictionRef.current}</div>
    <div>Prediction Count: {predictionCountRef.current}/{PREDICTION_THRESHOLD}</div>
  </div>
)}
```

### Tambahkan toggle debug di button group:

```typescript
<div className="button-group">
  {/* ... existing buttons ... */}
  
  <button onClick={() => setIsDebugMode(prev => !prev)}>
    {isDebugMode ? '🐛 Debug: ON' : '🐛 Debug: OFF'}
  </button>
</div>
```

---

## 📋 Checklist Implementasi

Gunakan checklist ini untuk memastikan semua fixes diterapkan:

- [ ] **Fix 1:** Throttle frame rate (add `lastPredictionTimeRef` & update `visualLoop`)
- [ ] **Fix 2:** Image quality (PNG atau JPEG 95%)
- [ ] **Fix 3:** Image resize (224x224)
- [ ] **Fix 4:** Normalize landmarks (add `normalizeLandmarks` function)
- [ ] **Fix 5:** Sort hands (add `sortHandsByPosition` function)
- [ ] **Fix 6:** Error handling (add retry mechanism)
- [ ] **Fix 7:** Debug mode (optional)

---

## 🧪 Testing

Setelah implementasi, test dengan skenario berikut:

### Test Case 1: SIBI (1 Tangan)
1. Pilih mode "SIBI (1 Tangan)"
2. Mulai deteksi
3. Tunjukkan huruf A, B, C secara bergantian
4. **Expected:** Huruf terdeteksi dengan konsisten, tidak ada lag

### Test Case 2: BISINDO (2 Tangan)
1. Pilih mode "BISINDO (2 Tangan)"
2. Mulai deteksi
3. Tunjukkan gesture 2 tangan
4. **Expected:** Deteksi stabil, tangan ter-sort dengan benar

### Test Case 3: Error Handling
1. Matikan backend
2. Mulai deteksi
3. **Expected:** Setelah 3 retry, muncul error message dan deteksi stop
4. Nyalakan backend lagi
5. Mulai deteksi lagi
6. **Expected:** Berfungsi normal kembali

### Test Case 4: Performance
1. Aktifkan debug mode
2. Periksa FPS di console
3. **Expected:** FPS rendering ~60, tapi prediction hanya ~5 per detik

---

## 📊 Expected Improvements

Setelah implementasi fixes:

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| Network requests/sec | ~60 | ~5 | **92% reduction** |
| Image quality loss | ~20% (JPEG 80%) | 0% (PNG) | **Better accuracy** |
| Resolution consistency | Variable | Fixed (224x224) | **Consistent** |
| Landmarks normalization | None | Bounding box | **Better features** |
| Hand order (BISINDO) | Random | Sorted by X | **Consistent** |
| Error recovery | None | 3 retries | **More robust** |

---

## 🔄 Next Steps Setelah Implementasi

1. **Monitor accuracy improvement** di production
2. **Collect metrics:**
   - Per-class accuracy untuk setiap huruf
   - Average confidence score
   - False positive/negative rate
3. **Koordinasi dengan ML team** untuk:
   - Verify preprocessing consistency dengan training
   - Consider retraining dengan augmented data
   - Implement confidence threshold di backend

---

## ⚠️ PENTING: Backend Changes Diperlukan

Beberapa fixes memerlukan perubahan di backend:

### Backend harus return confidence score:

```python
# Backend FastAPI (app.py)
@app.post("/predict")
async def predict(data: dict):
    # ... processing ...
    
    prediction = model.predict(processed_data)
    predicted_class = np.argmax(prediction[0])
    confidence = float(np.max(prediction[0]))  # ← Add this
    
    return {
        "prediction": class_labels[predicted_class],
        "confidence": confidence  # ← Return confidence
    }
```

### Frontend dapat menggunakan confidence:

```typescript
const result = await response.json();

// ✅ USE CONFIDENCE THRESHOLD
if (result.prediction && result.confidence > 0.85 && isDetectingRef.current) {
  // Only accept predictions with >85% confidence
  if (result.prediction === lastPredictionRef.current) {
    predictionCountRef.current += 1;
  } else {
    lastPredictionRef.current = result.prediction;
    predictionCountRef.current = 1;
  }
  if (predictionCountRef.current === PREDICTION_THRESHOLD) {
    setPredictionResult(prev => prev + result.prediction);
  }
}
```

---

**Created:** 2025-11-09  
**Status:** Ready for implementation  
**Estimated time:** 2-3 hours untuk semua fixes
