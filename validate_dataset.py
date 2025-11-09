#!/usr/bin/env python3
"""
Script untuk Validasi Dataset SignBridge
Memastikan konsistensi data training untuk model deteksi bahasa isyarat

Usage:
    python validate_dataset.py --dataset_path ./dataset_augmented --mode sibi
    python validate_dataset.py --dataset_path ./dataset_augmented --mode bisindo
"""

import os
import json
import argparse
from pathlib import Path
from typing import List, Dict, Tuple
import cv2
import mediapipe as mp

# Initialize MediaPipe Hands
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(
    static_image_mode=True,
    max_num_hands=2,
    min_detection_confidence=0.5
)

class DatasetValidator:
    def __init__(self, dataset_path: str, mode: str):
        self.dataset_path = Path(dataset_path)
        self.mode = mode.lower()
        self.expected_hands = 1 if self.mode == 'sibi' else 2
        
        self.issues = []
        self.stats = {
            'total_images': 0,
            'valid_images': 0,
            'invalid_hand_count': 0,
            'no_hands_detected': 0,
            'corrupted_images': 0,
            'missing_files': 0
        }
    
    def validate_image(self, image_path: Path) -> Tuple[bool, str]:
        """
        Validasi satu gambar
        Returns: (is_valid, error_message)
        """
        try:
            # Cek apakah file ada
            if not image_path.exists():
                return False, "File tidak ditemukan"
            
            # Baca gambar
            image = cv2.imread(str(image_path))
            if image is None:
                return False, "Gambar corrupt atau tidak bisa dibaca"
            
            # Konversi ke RGB
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            
            # Deteksi tangan
            results = hands.process(image_rgb)
            
            if not results.multi_hand_landmarks:
                return False, "Tidak ada tangan terdeteksi"
            
            detected_hands = len(results.multi_hand_landmarks)
            
            if detected_hands != self.expected_hands:
                return False, f"Expected {self.expected_hands} tangan, terdeteksi {detected_hands}"
            
            # Validasi landmark coordinates
            for hand_landmarks in results.multi_hand_landmarks:
                if len(hand_landmarks.landmark) != 21:
                    return False, f"Jumlah landmark tidak valid: {len(hand_landmarks.landmark)} (expected 21)"
                
                # Check if landmarks are normalized (0-1 range)
                for i, landmark in enumerate(hand_landmarks.landmark):
                    if not (0 <= landmark.x <= 1 and 0 <= landmark.y <= 1):
                        return False, f"Landmark {i} di luar range [0,1]: x={landmark.x}, y={landmark.y}"
            
            return True, "Valid"
            
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def validate_dataset(self) -> Dict:
        """
        Validasi seluruh dataset
        """
        print(f"\n{'='*60}")
        print(f"🔍 Memvalidasi Dataset: {self.dataset_path}")
        print(f"📋 Mode: {self.mode.upper()} (Expected: {self.expected_hands} tangan)")
        print(f"{'='*60}\n")
        
        # Cari semua file gambar
        image_extensions = ['.jpg', '.jpeg', '.png', '.webp']
        image_files = []
        
        for ext in image_extensions:
            image_files.extend(self.dataset_path.rglob(f"*{ext}"))
            image_files.extend(self.dataset_path.rglob(f"*{ext.upper()}"))
        
        if not image_files:
            print(f"❌ Tidak ada gambar ditemukan di {self.dataset_path}")
            return self.stats
        
        print(f"📁 Ditemukan {len(image_files)} gambar")
        print(f"⏳ Memproses...\n")
        
        # Validasi setiap gambar
        for idx, image_path in enumerate(image_files, 1):
            self.stats['total_images'] += 1
            
            is_valid, error_msg = self.validate_image(image_path)
            
            if is_valid:
                self.stats['valid_images'] += 1
            else:
                self.issues.append({
                    'file': str(image_path.relative_to(self.dataset_path)),
                    'error': error_msg
                })
                
                # Categorize issues
                if "tidak ditemukan" in error_msg.lower():
                    self.stats['missing_files'] += 1
                elif "corrupt" in error_msg.lower():
                    self.stats['corrupted_images'] += 1
                elif "tidak ada tangan" in error_msg.lower():
                    self.stats['no_hands_detected'] += 1
                elif "expected" in error_msg.lower():
                    self.stats['invalid_hand_count'] += 1
            
            # Progress indicator
            if idx % 50 == 0:
                progress = (idx / len(image_files)) * 100
                print(f"Progress: {idx}/{len(image_files)} ({progress:.1f}%)")
        
        return self.stats
    
    def print_report(self):
        """
        Print laporan validasi
        """
        print(f"\n{'='*60}")
        print(f"📊 LAPORAN VALIDASI DATASET")
        print(f"{'='*60}\n")
        
        total = self.stats['total_images']
        valid = self.stats['valid_images']
        invalid = total - valid
        
        print(f"✅ Total Gambar: {total}")
        print(f"✅ Valid: {valid} ({(valid/total*100):.1f}%)")
        print(f"❌ Invalid: {invalid} ({(invalid/total*100):.1f}%)\n")
        
        if invalid > 0:
            print(f"📋 Breakdown Masalah:")
            print(f"   • Jumlah tangan tidak sesuai: {self.stats['invalid_hand_count']}")
            print(f"   • Tidak ada tangan terdeteksi: {self.stats['no_hands_detected']}")
            print(f"   • Gambar corrupt: {self.stats['corrupted_images']}")
            print(f"   • File hilang: {self.stats['missing_files']}\n")
        
        if self.issues:
            print(f"\n⚠️ Daftar File Bermasalah (10 pertama):")
            print(f"{'─'*60}")
            for issue in self.issues[:10]:
                print(f"📄 {issue['file']}")
                print(f"   └─ {issue['error']}\n")
            
            if len(self.issues) > 10:
                print(f"... dan {len(self.issues) - 10} file lainnya\n")
        
        # Recommendations
        print(f"\n💡 REKOMENDASI:")
        print(f"{'─'*60}")
        
        if self.stats['invalid_hand_count'] > 0:
            print(f"• {self.stats['invalid_hand_count']} gambar memiliki jumlah tangan yang salah")
            print(f"  → Hapus atau pindahkan ke dataset yang sesuai")
        
        if self.stats['no_hands_detected'] > 0:
            print(f"• {self.stats['no_hands_detected']} gambar tidak memiliki tangan terdeteksi")
            print(f"  → Hapus dari dataset atau ambil ulang gambar dengan pencahayaan lebih baik")
        
        if self.stats['corrupted_images'] > 0:
            print(f"• {self.stats['corrupted_images']} gambar corrupt")
            print(f"  → Hapus dan ambil ulang gambar")
        
        if invalid == 0:
            print(f"✅ Dataset sudah valid dan siap untuk training!")
        else:
            print(f"\n⚠️ Perbaiki {invalid} gambar sebelum training untuk hasil optimal")
        
        print(f"\n{'='*60}\n")
    
    def save_report(self, output_path: str = "validation_report.json"):
        """
        Simpan laporan ke file JSON
        """
        report = {
            'dataset_path': str(self.dataset_path),
            'mode': self.mode,
            'expected_hands': self.expected_hands,
            'statistics': self.stats,
            'issues': self.issues
        }
        
        output_file = Path(output_path)
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        print(f"💾 Laporan lengkap disimpan ke: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Validasi Dataset SignBridge untuk Training Model'
    )
    parser.add_argument(
        '--dataset_path',
        type=str,
        required=True,
        help='Path ke folder dataset (contoh: ./dataset_augmented)'
    )
    parser.add_argument(
        '--mode',
        type=str,
        required=True,
        choices=['sibi', 'bisindo'],
        help='Mode deteksi: sibi (1 tangan) atau bisindo (2 tangan)'
    )
    parser.add_argument(
        '--output',
        type=str,
        default='validation_report.json',
        help='Path untuk menyimpan laporan (default: validation_report.json)'
    )
    
    args = parser.parse_args()
    
    # Validate dataset
    validator = DatasetValidator(args.dataset_path, args.mode)
    validator.validate_dataset()
    validator.print_report()
    validator.save_report(args.output)


if __name__ == "__main__":
    main()
