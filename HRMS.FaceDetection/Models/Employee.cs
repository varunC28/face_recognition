using System.Text.Json.Serialization;

namespace HRMS.FaceDetection.Models
{
    public class Employee
    {
        public int EmployeeId { get; set; }
        public string FirstName { get; set; } = string.Empty;
        public string LastName { get; set; } = string.Empty;
        public string? Email { get; set; }
        public string? Phone { get; set; }
        public string? Department { get; set; }
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

        /**
         * Navigation property to Attendance records.
         * [JsonIgnore] prevents circular reference issues during API serialization.
         */
        [JsonIgnore]
        public ICollection<Attendance> AttendanceRecords { get; set; } = new List<Attendance>();
    }
}