import {
  Component, ViewChild, ElementRef, OnInit, OnDestroy, signal
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AttendanceService } from '../../services/attendance.service';

@Component({
  selector: 'app-webcam-capture',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './webcam-capture.html',
  styleUrls: ['./webcam-capture.css']
})
export class WebcamCaptureComponent implements OnInit, OnDestroy {
  @ViewChild('video') videoElement!: ElementRef<HTMLVideoElement>;
  @ViewChild('canvas') canvasElement!: ElementRef<HTMLCanvasElement>;
  @ViewChild('fileInput') fileInput!: ElementRef<HTMLInputElement>;

  stream!: MediaStream;
  capturedImage = signal<string | null>(null);
  uploadedFileName = signal<string | null>(null);
  imageBlob: Blob | null = null;

  // State
  isProcessing = signal(false);
  cameraActive = signal(false);
  useUpload = signal(false);

  // Liveness
  isRecording = signal(false);
  recordingSeconds = signal(0);
  recordedFrames = signal<Blob[]>([]);
  livenessMessage = signal<string | null>(null);
  frameInterval: any;

  autoMode = signal(false);
  isMonitoring = signal(false);
  monitorInterval: any;

  // Employee
  employees = signal<any[]>([]);
  selectedEmployeeId = signal<number | null>(null);
  newEmployee = { firstName: '', lastName: '', email: '', department: '' };
  showAddEmployee = signal(false);

  // Results
  checkInResult = signal<any>(null);
  errorMessage = signal<string | null>(null);
  successMessage = signal<string | null>(null);

  // Attendance log
  todayAttendance = signal<any[]>([]);
  loadingAttendance = signal(false);

  // Active tab
  activeTab = signal<'checkin' | 'enroll' | 'log'>('checkin');

  constructor(private attendanceService: AttendanceService) { }

  ngOnInit() {
    this.loadEmployees();
    this.loadTodayAttendance();
  }

  loadEmployees() {
    this.attendanceService.getEmployees().subscribe({
      next: (res) => { this.employees.set(res.data || []); },
      error: (err) => { console.error('Failed to load employees', err); }
    });
  }

  loadTodayAttendance() {
    this.loadingAttendance.set(true);
    this.errorMessage.set(null);
    console.log('Fetching today attendance...');

    // Add a simple timeout for safety
    const timeoutTimer = setTimeout(() => {
      if (this.loadingAttendance()) {
        console.warn('Attendance load is taking longer than expected...');
      }
    }, 5000);

    this.attendanceService.getTodayAttendance().subscribe({
      next: (res) => {
        clearTimeout(timeoutTimer);
        console.log('Attendance data received:', res);
        this.todayAttendance.set(res.data || []);
        this.loadingAttendance.set(false);
        if (this.todayAttendance().length === 0) {
          console.log('No attendance records found for today.');
        }
      },
      error: (err) => {
        clearTimeout(timeoutTimer);
        this.loadingAttendance.set(false);
        this.errorMessage.set('Failed to load today\'s log. Please check your connection.');
        console.error('Attendance load error:', err);
      }
    });
  }

  // ── Camera ──────────────────────────────────────────────
  startCamera() {
    this.useUpload.set(false);
    this.clearResults();
    navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: 'user' } })
      .then((ms) => {
        this.stream = ms;
        this.videoElement.nativeElement.srcObject = ms;
        this.cameraActive.set(true);
        if (this.autoMode() && this.activeTab() === 'checkin') {
          this.startBlinkMonitoring();
        }
      })
      .catch((err) => { this.errorMessage.set('Camera error: ' + err.message); });
  }

  captureFromCamera() {
    const video = this.videoElement.nativeElement;
    const canvas = this.canvasElement.nativeElement;
    const ctx = canvas.getContext('2d')!;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    ctx.drawImage(video, 0, 0);

    // Compress and resize
    const compressedDataUrl = this.compressImage(canvas, 640);
    this.capturedImage.set(compressedDataUrl);
    this.imageBlob = this.dataURLtoBlob(compressedDataUrl);
    this.uploadedFileName.set('webcam-capture.jpg');
    this.stopCamera();
  }

  stopCamera() {
    this.stream?.getTracks().forEach(t => t.stop());
    this.cameraActive.set(false);
    this.stopBlinkMonitoring();
  }

  // ── Blink Trigger Monitoring ──────────────────────────
  toggleAutoMode() {
    this.autoMode.update(v => !v);
    if (this.autoMode() && this.cameraActive()) {
      this.startBlinkMonitoring();
    } else {
      this.stopBlinkMonitoring();
    }
  }

  startBlinkMonitoring() {
    if (this.isMonitoring() || !this.cameraActive()) return;

    this.isMonitoring.set(true);
    this.livenessMessage.set('✨ Auto-Mode active. Blink to start!');

    /**
     * Recursive monitoring loop for blink detection.
     * Uses 640x480 resolution to ensure dlib can reliably find landmarks.
     */
    const monitor = async () => {
      if (!this.isMonitoring() || this.isRecording() || this.isProcessing()) return;

      const video = this.videoElement.nativeElement;
      const canvas = this.canvasElement.nativeElement;
      const context = canvas.getContext('2d')!;

      // Extract a burst of 5 quick frames (~15fps) for the Python EAR calculation
      const burst: Blob[] = [];
      const captureFrame = () => {
        canvas.width = 640;
        canvas.height = 480;
        context.drawImage(video, 0, 0, 640, 480);
        return new Promise<void>(resolve => {
          canvas.toBlob(b => { if (b) burst.push(b); resolve(); }, 'image/jpeg', 0.5);
        });
      };

      for (let i = 0; i < 5; i++) {
        if (!this.isMonitoring()) return;
        await captureFrame();
        await new Promise(r => setTimeout(r, 60)); // 60ms delay between burst frames
      }

      if (!this.isMonitoring()) return;

      const fd = new FormData();
      burst.forEach(b => fd.append('frames', b, 'monitor.jpg'));

      // Forward burst to the backend ChallengeBlink endpoint
      this.attendanceService.challengeBlink(fd).subscribe({
        next: (res: any) => {
          // If a blink is detected, we stop the monitor and trigger the formal check-in
          if (this.isMonitoring() && res.success && res.blink_detected) {
            console.log('✨ Blink detected! Auto-starting...');
            this.stopBlinkMonitoring();
            this.startRecording();
          } else if (this.isMonitoring()) {
            // No blink found; schedule next pulse after short rest to save CPU
            this.monitorInterval = setTimeout(monitor, 400);
          }
        },
        error: () => {
          if (this.isMonitoring()) {
            this.monitorInterval = setTimeout(monitor, 2000); // Back off on network error
          }
        }
      });
    };

    this.monitorInterval = setTimeout(monitor, 500);
  }

  stopBlinkMonitoring() {
    this.isMonitoring.set(false);
    if (this.monitorInterval) {
      clearTimeout(this.monitorInterval);
      this.monitorInterval = null;
    }
  }

  // ── Liveness Recording ──────────────────────────────────
  startRecording() {
    this.useUpload.set(false);
    this.clearResults();

    if (!this.videoElement || !this.canvasElement) {
      this.errorMessage.set('Video or Canvas not available');
      return;
    }

    this.isRecording.set(true);
    this.recordedFrames.set([]);
    this.recordingSeconds.set(0);
    this.livenessMessage.set('Recording... Please look at the camera and blink gently.');

    const video = this.videoElement.nativeElement;
    const canvas = this.canvasElement.nativeElement;
    const context = canvas.getContext('2d');

    if (!context) {
      this.errorMessage.set('Cannot get canvas context');
      return;
    }

    let frames: Blob[] = [];

    // Capture frames at ~15 FPS for 2 seconds (30 frames)
    this.frameInterval = setInterval(() => {
      if (!this.isRecording()) {
        clearInterval(this.frameInterval);
        return;
      }

      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      context.drawImage(video, 0, 0);

      canvas.toBlob((blob) => {
        if (blob && frames.length < 30) {
          frames.push(blob);
        }

        this.recordingSeconds.set(Math.floor(frames.length / 15));

        // Auto-stop after 2 seconds
        if (frames.length >= 30) {
          this.recordedFrames.set(frames);
          this.stopRecording();

          // Automatically trigger check-in (supports auto-ID if no employee selected)
          this.checkIn();
        }
      }, 'image/jpeg');
    }, 67);
  }

  stopRecording() {
    this.isRecording.set(false);
    clearInterval(this.frameInterval);

    if (this.recordedFrames().length < 5 && this.activeTab() === 'checkin') {
      this.errorMessage.set('Not enough frames recorded. Please record for 2 seconds.');
      this.livenessMessage.set(null);
    } else {
      this.livenessMessage.set('Recording complete. Ready for check-in.');
    }
  }

  // ── File upload ─────────────────────────────────────────
  triggerUpload() {
    this.useUpload.set(true);
    this.fileInput.nativeElement.click();
  }

  onFileSelected(event: Event) {
    const input = event.target as HTMLInputElement;
    if (!input.files?.length) return;
    const file = input.files[0];
    this.imageBlob = file;
    this.uploadedFileName.set(file.name);
    const reader = new FileReader();
    reader.onload = (e) => { this.capturedImage.set(e.target?.result as string); };
    reader.readAsDataURL(file);
    this.clearResults();
  }

  /**
   * Main Check-in logic. Handles both Liveness verification (multi-frame) 
   * and standard capture recognition.
   */
  checkIn() {
    const livenessActive = this.recordedFrames().length >= 5 && this.activeTab() === 'checkin';

    // Safety guard: Must have an employee or be in Auto-ID mode via Liveness
    if (!this.selectedEmployeeId() && !livenessActive) {
      this.errorMessage.set('Please select an employee.');
      return;
    }

    if (livenessActive) {
      this.isProcessing.set(true);
      this.clearResults();
      this.livenessMessage.set('Analyzing frames for liveness and recognizing face...');

      const fd = new FormData();
      this.recordedFrames().forEach((frame, index) => {
        fd.append('frames', frame, `frame_${index}.jpg`);
      });

      // employeeId 0 signals to the backend to perform Auto-Identification
      fd.append('employeeId', (this.selectedEmployeeId() || 0).toString());

      this.attendanceService.checkInWithLiveness(fd).subscribe({
        next: (res) => {
          this.isProcessing.set(false);
          if (res.success) {
            this.successMessage.set(`✅ ${res.message}`);
            this.livenessMessage.set(`Liveness Confidence: ${(res.livenessConfidence * 100).toFixed(1)}% | Match Confidence: ${(res.confidence * 100).toFixed(1)}%`);
            this.checkInResult.set(res);
            this.loadTodayAttendance();
          } else {
            this.errorMessage.set('❌ ' + (res.message || 'Check-in failed'));
            if (res.reasons) {
              this.livenessMessage.set('Reasons: ' + res.reasons.join(', '));
            } else {
              this.livenessMessage.set(null);
            }
          }
        },
        error: (err) => {
          this.isProcessing.set(false);
          this.errorMessage.set('❌ API error: ' + (err.error?.message || err.message));
          this.livenessMessage.set(null);
        }
      });
      return;
    }

    if (!this.imageBlob) { this.errorMessage.set('Please capture or upload an image first.'); return; }

    this.isProcessing.set(true);
    this.clearResults();

    const fd = new FormData();
    fd.append('imageFile', this.imageBlob, this.uploadedFileName() || 'capture.jpg');

    this.attendanceService.checkIn(fd, this.selectedEmployeeId()!).subscribe({
      next: (res) => {
        this.isProcessing.set(false);
        if (res.success) {
          this.successMessage.set(`✅ Check-in successful for ${res.employeeName}!`);
          this.checkInResult.set(res);
          this.loadTodayAttendance();
        } else {
          this.errorMessage.set('❌ ' + (res.message || 'Check-in failed'));
        }
      },
      error: (err) => {
        this.isProcessing.set(false);
        this.errorMessage.set('❌ API error: ' + (err.error?.message || err.message));
      }
    });
  }

  // ── Enroll ──────────────────────────────────────────────
  enroll() {
    if (!this.imageBlob) { this.errorMessage.set('Please capture or upload a face image first.'); return; }
    if (!this.selectedEmployeeId()) { this.errorMessage.set('Please select an employee to enroll.'); return; }

    this.isProcessing.set(true);
    this.clearResults();
    const fd = new FormData();
    fd.append('imageFile', this.imageBlob, this.uploadedFileName() || 'enroll.jpg');

    this.attendanceService.enroll(fd, this.selectedEmployeeId()!).subscribe({
      next: (res) => {
        this.isProcessing.set(false);
        if (res.success) {
          this.successMessage.set(`✅ ${res.message}`);
        } else {
          this.errorMessage.set('❌ ' + (res.message || 'Enrollment failed'));
        }
      },
      error: (err) => {
        this.isProcessing.set(false);
        this.errorMessage.set('❌ Enroll error: ' + (err.error?.message || err.message));
      }
    });
  }

  // ── Add Employee ─────────────────────────────────────────
  addEmployee() {
    if (!this.newEmployee.firstName || !this.newEmployee.lastName) {
      this.errorMessage.set('First and last name are required.'); return;
    }
    this.attendanceService.addEmployee(this.newEmployee).subscribe({
      next: (res) => {
        this.successMessage.set(`✅ Employee added with ID ${res.employeeId}`);
        this.showAddEmployee.set(false);
        this.newEmployee = { firstName: '', lastName: '', email: '', department: '' };
        this.loadEmployees();
      },
      error: (err) => { this.errorMessage.set('❌ ' + (err.error?.message || err.message)); }
    });
  }

  // ── Helpers ──────────────────────────────────────────────
  clearResults() {
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.checkInResult.set(null);
    this.livenessMessage.set(null);
  }

  reset() {
    this.capturedImage.set(null);
    this.imageBlob = null;
    this.uploadedFileName.set(null);
    this.recordedFrames.set([]);
    this.recordingSeconds.set(0);
    this.stopBlinkMonitoring();
    this.clearResults();
    if (this.fileInput) this.fileInput.nativeElement.value = '';

    if (this.autoMode() && this.cameraActive()) {
      setTimeout(() => this.startBlinkMonitoring(), 500);
    }
  }

  dataURLtoBlob(dataurl: string): Blob {
    const arr = dataurl.split(',');
    const mime = arr[0].match(/:(.*?);/)![1];
    const bstr = atob(arr[1]);
    let n = bstr.length;
    const u8 = new Uint8Array(n);
    while (n--) u8[n] = bstr.charCodeAt(n);
    return new Blob([u8], { type: mime });
  }

  formatTime(dt: string): string {
    if (!dt) return '—';
    return new Date(dt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  }

  compressImage(canvas: HTMLCanvasElement, maxWidth: number): string {
    const originalWidth = canvas.width;
    const originalHeight = canvas.height;
    const ratio = originalHeight / originalWidth;

    // Scale down if larger
    const targetWidth = Math.min(originalWidth, maxWidth);
    const targetHeight = targetWidth * ratio;

    const tempCanvas = document.createElement('canvas');
    tempCanvas.width = targetWidth;
    tempCanvas.height = targetHeight;
    const ctx = tempCanvas.getContext('2d')!;
    ctx.drawImage(canvas, 0, 0, targetWidth, targetHeight);

    return tempCanvas.toDataURL('image/jpeg', 0.85); // 85% quality
  }

  ngOnDestroy() { this.stopCamera(); }
}