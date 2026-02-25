using System.Text.Json.Serialization;
using System.ComponentModel.DataAnnotations.Schema;

namespace HRMS.FaceDetection.Models
{
    public class Attendance
    {
        public int AttendanceId { get; set; }
        public int EmployeeId { get; set; }
        public DateTime CheckInTime { get; set; }
        public DateTime? CheckOutTime { get; set; }
        public double? FaceMatchConfidence { get; set; }
        public string? ImagePath { get; set; }
        public bool IsVerified { get; set; } = true;
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

        public Employee? Employee { get; set; }
    }
}