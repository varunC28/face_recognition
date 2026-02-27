import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class AttendanceService {
  // .NET API Base URL (Standard dev port 5000)
  private apiUrl = 'http://localhost:5000/api/attendance';

  constructor(private http: HttpClient) { }

  detectFace(formData: FormData): Observable<any> {
    return this.http.post(`${this.apiUrl}/detect-face`, formData);
  }

  checkIn(formData: FormData, employeeId: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/check-in?employeeId=${employeeId}`, formData);
  }

  checkInWithLiveness(formData: FormData): Observable<any> {
    return this.http.post(`${this.apiUrl}/check-in-with-liveness`, formData);
  }

  /**
   * Hands-free monitoring endpoint.
   * Sends 5-frame bursts to check for a trigger blink.
   */
  challengeBlink(formData: FormData): Observable<any> {
    return this.http.post(`${this.apiUrl}/challenge-blink`, formData);
  }

  enroll(formData: FormData, employeeId: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/enroll?employeeId=${employeeId}`, formData);
  }

  getTodayAttendance(): Observable<any> {
    return this.http.get(`${this.apiUrl}/today-attendance`);
  }

  getEmployees(): Observable<any> {
    return this.http.get(`${this.apiUrl}/employees`);
  }

  addEmployee(employee: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/add-employee`, employee);
  }
}
