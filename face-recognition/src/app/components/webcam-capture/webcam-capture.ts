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

  // ── Check-in ────────────────────────────────────────────
  checkIn() {
    if (!this.imageBlob) { this.errorMessage.set('Please capture or upload an image first.'); return; }
    if (!this.selectedEmployeeId()) { this.errorMessage.set('Please select an employee.'); return; }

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
  }

  reset() {
    this.capturedImage.set(null);
    this.imageBlob = null;
    this.uploadedFileName.set(null);
    this.clearResults();
    if (this.fileInput) this.fileInput.nativeElement.value = '';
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