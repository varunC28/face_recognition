using HRMS.FaceDetection.Data;
using HRMS.FaceDetection.Models;
using HRMS.FaceDetection.Services;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using System.Threading.Tasks;

namespace HRMS.FaceDetection.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class AttendanceController : ControllerBase
    {
        private readonly IFaceDetectionService _faceDetectionService;
        private readonly AppDbContext _dbContext;
        private readonly ILogger<AttendanceController> _logger;

        public AttendanceController(
            IFaceDetectionService faceDetectionService,
            AppDbContext dbContext,
            ILogger<AttendanceController> logger)
        {
            _faceDetectionService = faceDetectionService;
            _dbContext = dbContext;
            _logger = logger;
        }

        [HttpPost("detect-face")]
        public async Task<IActionResult> DetectFace(IFormFile imageFile)
        {
            if (imageFile == null || imageFile.Length == 0)
            {
                return BadRequest("No image provided");
            }

            try
            {
                using var memoryStream = new MemoryStream();
                await imageFile.CopyToAsync(memoryStream);
                var result = await _faceDetectionService.DetectFaceAsync(memoryStream.ToArray());

                if (!result.Success)
                {
                    return Ok(new { success = false, message = result.ErrorMessage });
                }

                return Ok(result);
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error in face detection: {ex.Message}");
                return StatusCode(500, new { message = "Error processing image" });
            }
        }

        [HttpPost("check-in")]
        public async Task<IActionResult> CheckIn(IFormFile imageFile, [FromQuery] int employeeId)
        {
            if (imageFile == null)
            {
                return BadRequest(new { message = "No image provided" });
            }

            try
            {
                using var memoryStream = new MemoryStream();
                await imageFile.CopyToAsync(memoryStream);
                var imageData = memoryStream.ToArray();

                // Call RecognizeFace instead of just DetectFace
                var result = await _faceDetectionService.RecognizeFaceAsync(imageData);

                if (!result.Success)
                {
                    return Ok(new { success = false, message = result.ErrorMessage ?? "Face not recognized" });
                }

                if (result.FacesDetected != 1)
                {
                    return Ok(new { success = false, message = $"Expected 1 face, but found {result.FacesDetected}" });
                }

                // Security check: If the recognized ID doesn't match the one they claim to be
                if (result.EmployeeId != employeeId)
                {
                    return Ok(new { 
                        success = false, 
                        message = $"Face doesn't match Employee #{employeeId}. Recognized as #{result.EmployeeId} ({result.EmployeeName})" 
                    });
                }

                var attendance = new Attendance
                {
                    EmployeeId = employeeId,
                    CheckInTime = DateTime.UtcNow,
                    FaceMatchConfidence = result.Confidence,
                    IsVerified = true,
                    CreatedAt = DateTime.UtcNow
                };

                _dbContext.Attendance.Add(attendance);
                await _dbContext.SaveChangesAsync();

                var employee = await _dbContext.Employees.FindAsync(employeeId);

                return Ok(new
                {
                    success = true,
                    message = $"Check-in successful for {employee?.FirstName ?? "Employee"}",
                    employeeName = $"{employee?.FirstName} {employee?.LastName}",
                    confidence = result.Confidence,
                    timestamp = DateTime.UtcNow
                });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Check-in error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpGet("today-attendance")]
        public async Task<IActionResult> GetTodayAttendance()
        {
            try
            {
                var today = DateTime.UtcNow.Date;
                var records = await _dbContext.Attendance
                    .Where(a => a.CheckInTime.Date == today)
                    .Include(a => a.Employee)
                    .OrderByDescending(a => a.CheckInTime)
                    .ToListAsync();

                return Ok(new { success = true, data = records });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error fetching attendance: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpPost("enroll")]
        public async Task<IActionResult> EnrollEmployee(
            IFormFile imageFile,
            [FromQuery] int employeeId)
        {
            if (imageFile == null || imageFile.Length == 0)
                return BadRequest(new { message = "No image provided" });

            var employee = await _dbContext.Employees.FindAsync(employeeId);
            if (employee == null)
                return NotFound(new { message = $"Employee {employeeId} not found" });

            try
            {
                var result = await _faceDetectionService.EnrollFaceAsync(imageFile, employeeId);
                if (!result.Success)
                    return Ok(new { success = false, message = result.ErrorMessage });

                return Ok(new
                {
                    success = true,
                    message = $"Face enrolled successfully for {employee.FirstName} {employee.LastName}",
                    employeeId
                });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Enrollment error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpGet("employees")]
        public async Task<IActionResult> GetEmployees()
        {
            try
            {
                var employees = await _dbContext.Employees
                    .Select(e => new { e.EmployeeId, e.FirstName, e.LastName, e.Email, e.Department })
                    .ToListAsync();
                return Ok(new { success = true, data = employees });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error fetching employees: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpPost("add-employee")]
        public async Task<IActionResult> AddEmployee([FromBody] Employee employee)
        {
            try
            {
                employee.CreatedAt = DateTime.UtcNow;
                _dbContext.Employees.Add(employee);
                await _dbContext.SaveChangesAsync();
                return Ok(new { success = true, employeeId = employee.EmployeeId, message = "Employee added" });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error adding employee: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }
    }
}
