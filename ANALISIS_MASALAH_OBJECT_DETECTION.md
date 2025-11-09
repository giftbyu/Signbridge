# Analisis Masalah Object Detection - SignBridge

## 🔍 Masalah yang Teridentifikasi

### 1. **Masalah Preprocessing Data (KRITIS)**

#### Lokasi: `src/app/page.tsx` - Fungsi `sendToServer()`

**Masalah:**
```typescript
// Baris 157: Kompresi JPEG dengan kualitas 0.8 (80%)
const imageData = canvas.toDataURL("image/jpeg", 0.8);
```

**Dampak:**
- Kompresi JPEG menyebabkan loss of information pada detail tangan
- Kualitas 80% mungkin mengurangi akurasi model CNN (EfficientNetB0)
- Inconsistent dengan preprocessing saat training (jika training menggunakan gambar tanpa kompresi)

**Solusi yang Disarankan:**
```typescript
// Gunakan PNG (lossless) atau tingkatkan kualitas JPEG ke 0.95+
const imageData = canvas.toDataURL("image/png");
// ATAU
const imageData = canvas.toDataURL("image/jpeg", 0.95);
```

---

### 2. **Masalah Normalisasi Landmarks (KRITIS)**

#### Lokasi: `src/app/page.tsx` - Fungsi `sendToServer()`

**Masalah:**
```typescript
// Baris 167: Landmarks dikirim langsung tanpa preprocessing
body: JSON.stringify({ image: imageData, landmarks, mode: detectionMode }),
```

**Landmarks dari MediaPipe** menggunakan koordinat normalized (0-1) dengan format:
```typescript
type Landmark = { x: number; y: number; z: number; visibility?: number };
```

**Masalah Potensial:**
1. **Tidak ada normalisasi konsisten** - Jika model ditraining dengan normalisasi spesifik (misal: center-crop, scale landmarks), inference harus menggunakan preprocessing yang sama
2. **Koordinat Z tidak dinormalisasi** - Depth information (z) mungkin memiliki skala berbeda
3. **Tidak ada handling untuk 2 tangan** - BISINDO menggunakan 2 tangan, tapi tidak ada logic untuk mengurutkan/membedakan tangan kiri vs kanan

**Solusi yang Disarankan:**
```typescript
// Tambahkan fungsi normalisasi landmarks
const normalizeLandmarks = (landmarks: NormalizedLandmark[][]) => {
  return landmarks.map(hand => {
    // 1. Hitung bounding box untuk normalisasi
    const xs = hand.map(lm => lm.x);
    const ys = hand.map(lm => lm.y);
    const zs = hand.map(lm => lm.z);
    
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const minZ = Math.min(...zs);
    const maxZ = Math.max(...zs);
    
    // 2. Normalize ke range [0, 1] atau [-1, 1]
    return hand.map(lm => ({
      x: (lm.x - minX) / (maxX - minX || 1),
      y: (lm.y - minY) / (maxY - minY || 1),
      z: (lm.z - minZ) / (maxZ - minZ || 1)
    }));
  });
};

// Gunakan sebelum mengirim ke server
const normalizedLandmarks = normalizeLandmarks(landmarks);
```

---

### 3. **Masalah Threshold Prediksi**

#### Lokasi: `src/app/page.tsx` - Baris 48

**Masalah:**
```typescript
const PREDICTION_THRESHOLD = 5;
```

**Analisis:**
- Threshold 5 berarti karakter baru hanya ditambahkan setelah 5 prediksi konsisten
- Terlalu tinggi → User harus menahan pose lebih lama (UX buruk)
- Terlalu rendah → Banyak false positive

**Masalah Lain:**
- Tidak ada **confidence score** dari model
- Tidak ada handling untuk **"no gesture"** atau **"uncertain predictions"**
- Sistem hanya mengandalkan consistency, bukan probability

**Solusi yang Disarankan:**
1. Minta backend mengirim confidence score:
```typescript
const result = await response.json();
if (result.prediction && result.confidence > 0.85 && isDetectingRef.current) {
  // Tambahkan prediksi
}
```

2. Implementasi sliding window untuk smooth prediction:
```typescript
const predictionWindow = useRef<string[]>([]);

// Dalam response handler
predictionWindow.current.push(result.prediction);
if (predictionWindow.current.length > 10) {
  predictionWindow.current.shift(); // Keep only last 10
}

// Get most frequent prediction in window
const mostFrequent = getMostFrequentPrediction(predictionWindow.current);
if (countFrequency(mostFrequent) >= 7) { // 7 out of 10
  setPredictionResult(prev => prev + mostFrequent);
  predictionWindow.current = [];
}
```

---

### 4. **Masalah Handling Multiple Hands (BISINDO)**

#### Lokasi: `src/app/page.tsx`

**Masalah:**
- MediaPipe di-set untuk mendeteksi 2 tangan (numHands: 2)
- Tapi tidak ada logic untuk menentukan urutan tangan (left/right)
- BISINDO memerlukan informasi kedua tangan secara bersamaan

**Code Saat Ini:**
```typescript
// Baris 82: Deteksi 2 tangan
runningMode: "VIDEO", numHands: 2,

// Baris 167: Semua landmarks dikirim tanpa preprocessing
body: JSON.stringify({ image: imageData, landmarks, mode: detectionMode }),
```

**Masalah:**
1. MediaPipe tidak menjamin urutan tangan konsisten (kadang [left, right], kadang [right, left])
2. Tidak ada logic untuk memisahkan/mengurutkan tangan berdasarkan posisi X
3. Model training mungkin expect format tertentu (misal: selalu left hand first)

**Solusi yang Disarankan:**
```typescript
const sortHandsByPosition = (landmarks: NormalizedLandmark[][]) => {
  if (landmarks.length < 2) return landmarks;
  
  // Urutkan berdasarkan posisi X (tangan kiri biasanya di sebelah kiri frame)
  return [...landmarks].sort((handA, handB) => {
    const avgXA = handA.reduce((sum, lm) => sum + lm.x, 0) / handA.length;
    const avgXB = handB.reduce((sum, lm) => sum + lm.x, 0) / handB.length;
    return avgXA - avgXB;
  });
};

// Dalam sendToServer
const sortedLandmarks = sortHandsByPosition(landmarks);
```

---

### 5. **Masalah Video Frame Rate & Timing**

#### Lokasi: `src/app/page.tsx` - Fungsi `visualLoop()`

**Masalah:**
```typescript
// Baris 204: Loop berjalan setiap frame (60 FPS)
requestRef.current = requestAnimationFrame(visualLoop);

// Baris 194: Prediksi dikirim ke server SETIAP frame saat detecting
if (isDetectingRef.current) {
  await sendToServer(results.landmarks);
}
```

**Dampak:**
- Server dibombardir dengan 60 request/detik (60 FPS)
- Latency tinggi, bottle neck di network/server
- Prediksi tidak stabil karena terlalu banyak request

**Solusi yang Disarankan:**
```typescript
let lastPredictionTime = 0;
const PREDICTION_INTERVAL = 200; // 200ms = 5 FPS untuk prediksi

const visualLoop = async () => {
  if (handLandmarkerRef.current && videoRef.current && videoRef.current.readyState === 4) {
    const results = handLandmarkerRef.current.detectForVideo(videoRef.current, performance.now());
    
    if (results.landmarks && results.landmarks.length > 0) {
      drawOnCanvas(results.landmarks);
      
      // Throttle prediction requests
      const now = performance.now();
      if (isDetectingRef.current && (now - lastPredictionTime) >= PREDICTION_INTERVAL) {
        lastPredictionTime = now;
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

### 6. **Masalah Image Resolution**

#### Lokasi: `src/app/page.tsx` - Fungsi `sendToServer()`

**Masalah:**
```typescript
// Baris 152-153: Menggunakan video resolution asli
canvas.width = videoRef.current.videoWidth;
canvas.height = videoRef.current.videoHeight;
```

**Masalah Potensial:**
1. Video resolution bisa sangat bervariasi (320p - 1080p+)
2. Model mungkin ditraining dengan resolution spesifik (misal: 224x224 untuk EfficientNetB0)
3. Tidak ada resizing/cropping ke ukuran yang konsisten

**Solusi yang Disarankan:**
```typescript
// Resize ke ukuran yang digunakan saat training
const TARGET_WIDTH = 224;  // Standard untuk EfficientNetB0
const TARGET_HEIGHT = 224;

const canvas = document.createElement("canvas");
canvas.width = TARGET_WIDTH;
canvas.height = TARGET_HEIGHT;
const ctx = canvas.getContext("2d");
if (!ctx) return;

// Draw dengan scaling
ctx.drawImage(
  videoRef.current, 
  0, 0, videoRef.current.videoWidth, videoRef.current.videoHeight,
  0, 0, TARGET_WIDTH, TARGET_HEIGHT
);
```

---

### 7. **Masalah Error Handling**

#### Lokasi: `src/app/page.tsx` - Fungsi `sendToServer()`

**Masalah:**
```typescript
// Baris 182-185: Error hanya di-log, detection langsung berhenti
catch (err) {
  console.error("Failed to send data to server:", err);
  setIsDetecting(false);  // ❌ Menghentikan deteksi sepenuhnya
}
```

**Dampak:**
- Satu kali error = detection stop
- Tidak ada retry mechanism
- User harus manual restart

**Solusi yang Disarankan:**
```typescript
const maxRetries = 3;
let retryCount = 0;

catch (err) {
  console.error("Failed to send data to server:", err);
  retryCount++;
  
  if (retryCount >= maxRetries) {
    setError("Server tidak dapat dijangkau. Pastikan backend berjalan.");
    setIsDetecting(false);
  }
  // Jangan langsung stop, biarkan retry di frame berikutnya
}
```

---

## 📊 Ringkasan Prioritas Masalah

| Priority | Masalah | Impact | Effort |
|----------|---------|--------|--------|
| 🔴 HIGH | Normalisasi Landmarks tidak konsisten | CRITICAL | Medium |
| 🔴 HIGH | Frame rate terlalu tinggi (60 FPS) | HIGH | Low |
| 🟡 MEDIUM | Image compression (JPEG 80%) | MEDIUM | Low |
| 🟡 MEDIUM | Image resolution tidak konsisten | MEDIUM | Medium |
| 🟡 MEDIUM | Multi-hand ordering (BISINDO) | MEDIUM | Medium |
| 🟢 LOW | Threshold prediction logic | LOW | High |
| 🟢 LOW | Error handling | LOW | Low |

---

## 🎯 Rekomendasi Action Plan

### Phase 1: Quick Fixes (1-2 jam)
1. ✅ Reduce frame rate untuk prediksi (5-10 FPS)
2. ✅ Tingkatkan image quality ke PNG atau JPEG 95%
3. ✅ Tambahkan retry mechanism di error handling

### Phase 2: Data Consistency (2-4 jam)
4. ✅ Implementasi image resizing ke 224x224
5. ✅ Implementasi normalisasi landmarks yang konsisten
6. ✅ Sorting hands untuk BISINDO

### Phase 3: Model Improvements (Perlu koordinasi dengan ML team)
7. ⚠️ Minta backend return confidence score
8. ⚠️ Review preprocessing di training vs inference
9. ⚠️ Implementasi sliding window prediction

---

## 🛠️ Tools untuk Debugging

### 1. Visualisasi Landmarks
Tambahkan debug mode untuk melihat landmarks yang dikirim:
```typescript
const debugLandmarks = (landmarks: NormalizedLandmark[][]) => {
  console.log("Sending landmarks:", JSON.stringify(landmarks, null, 2));
};
```

### 2. Monitoring Prediction Confidence
Log confidence score dari backend:
```typescript
console.log(`Prediction: ${result.prediction}, Confidence: ${result.confidence}`);
```

### 3. Frame Rate Monitor
```typescript
let frameCount = 0;
let lastTime = performance.now();

setInterval(() => {
  const now = performance.now();
  const fps = frameCount / ((now - lastTime) / 1000);
  console.log(`FPS: ${fps.toFixed(2)}`);
  frameCount = 0;
  lastTime = now;
}, 1000);
```

---

## 📝 Catatan untuk ML Team

**Perlu Verifikasi:**
1. Ukuran input image yang digunakan saat training (224x224? 256x256?)
2. Metode normalisasi landmarks yang digunakan saat training
3. Format data untuk 2-hand detection (BISINDO)
4. Augmentasi yang digunakan saat training (flip, rotation, brightness, dll)
5. Class distribution di dataset (apakah balanced?)
6. Confidence threshold yang optimal untuk production

**Data yang Harus Dikumpulkan:**
- Per-class accuracy untuk setiap huruf (A-Z)
- Confusion matrix untuk melihat huruf mana yang sering tertukar
- Real-time latency di production environment
- False positive/negative rate

---

**Dibuat:** 2025-11-09  
**Status:** Menunggu implementasi fixes  
**Next Steps:** Implementasi Phase 1 quick fixes
