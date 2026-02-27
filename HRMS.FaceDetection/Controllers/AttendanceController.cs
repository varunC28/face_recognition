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

        [HttpPost("check-in-with-liveness")]
        public async Task<IActionResult> CheckInWithLiveness([FromForm] List<IFormFile> frames, [FromForm] int employeeId)
        {
            // Pre-check: Ensure enough frames are provided for liveness detection.
            if (frames == null || frames.Count < 5)
            {
                return BadRequest(new { message = "At least 5 frames required for liveness detection." });
            }

            try
            {
                // Step 1: Liveness Verification
                // We send the full frame burst to the Python service to verify it's a real person (not a photo/screen).
                var livenessResult = await _faceDetectionService.VerifyLivenessAsync(frames);

                if (!livenessResult.IsAlive)
                {
                    // If liveness fails, we block the check-in immediately to prevent spoofing.
                    return Ok(new
                    {
                        success = false,
                        message = "Liveness check failed. Possible spoofing detected.",
                        spoofRisk = livenessResult.SpoofRisk,
                        reasons = livenessResult.Details?.Reasons
                    });
                }

                // Step 2: Face Recognition
                // Using a middle frame for recognition as it's likely the person is most centered then.
                var firstFrame = frames[frames.Count / 2]; 
                using var memoryStream = new MemoryStream();
                await firstFrame.CopyToAsync(memoryStream);
                var imageData = memoryStream.ToArray();

                // Face identification call to Python service
                var recognitionResult = await _faceDetectionService.RecognizeFaceAsync(imageData);

                if (!recognitionResult.Success)
                {
                    return Ok(new { success = false, message = recognitionResult.ErrorMessage ?? "Face not recognized" });
                }

                if (recognitionResult.FacesDetected != 1)
                {
                    return Ok(new { success = false, message = $"Expected 1 face, but found {recognitionResult.FacesDetected}" });
                }

                /**
                 * Auto-Identification Logic:
                 * If employeeId is 0, the system accepts whoever is recognized by the AI.
                 * Otherwise, it strictly verifies that the recognized ID matches the selected ID.
                 */
                int finalId = employeeId;
                if (employeeId <= 0 || employeeId == 1) // 1 is often the first ID and can be a placeholder
                {
                    if (recognitionResult.EmployeeId.HasValue)
                    {
                        finalId = recognitionResult.EmployeeId.Value;
                    }
                }

                if (recognitionResult.EmployeeId != finalId)
                {
                    return Ok(new { 
                        success = false, 
                        message = $"Face doesn't match selected Employee #{finalId}. Recognized as {recognitionResult.EmployeeName}." 
                    });
                }

                // Step 3: Record attendance
                var attendance = new Attendance
                {
                    EmployeeId = finalId,
                    CheckInTime = DateTime.UtcNow,
                    FaceMatchConfidence = recognitionResult.Confidence,
                    IsVerified = true,
                    CreatedAt = DateTime.UtcNow
                };

                _dbContext.Attendance.Add(attendance);
                await _dbContext.SaveChangesAsync();

                var employee = await _dbContext.Employees.FindAsync(employeeId);

                return Ok(new
                {
                    success = true,
                    message = $"Check-in successful! Liveness verified.",
                    employeeName = $"{employee?.FirstName} {employee?.LastName}",
                    livenessConfidence = livenessResult.Confidence,
                    confidence = recognitionResult.Confidence,
                    timestamp = DateTime.UtcNow
                });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Checkin liveness Error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpPost("challenge-blink")]
        public async Task<IActionResult> ChallengeBlink([FromForm] List<IFormFile> frames)
        {
            if (frames == null || frames.Count == 0)
                return BadRequest(new { message = "No frames provided" });

            try
            {
                var result = await _faceDetectionService.ChallengeBlinkAsync(frames);
                return Ok(result); // Returns { success, blink_detected, confidence }
            }
            catch (Exception ex)
            {
                _logger.LogError($"Blink challenge error: {ex.Message}");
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
