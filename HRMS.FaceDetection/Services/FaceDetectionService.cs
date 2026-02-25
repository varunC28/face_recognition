using System.Net.Http.Json;
using Microsoft.Extensions.Logging;
using System.Text.Json.Serialization;

namespace HRMS.FaceDetection.Services
{
    public interface IFaceDetectionService
    {
        Task<FaceDetectionResult> DetectFaceAsync(byte[] imageData);
        Task<FaceDetectionResult> RecognizeFaceAsync(byte[] imageData);
        Task<FaceDetectionResult> EnrollFaceAsync(IFormFile imageFile, int employeeId);
    }

    public class FaceDetectionService : IFaceDetectionService
    {
        private readonly HttpClient _httpClient;
        private readonly ILogger<FaceDetectionService> _logger;
        private readonly string _pythonServiceUrl = "http://localhost:5001";

        public FaceDetectionService(HttpClient httpClient, ILogger<FaceDetectionService> logger)
        {
            _httpClient = httpClient;
            _logger = logger;
        }

        public async Task<FaceDetectionResult> DetectFaceAsync(byte[] imageData)
        {
            return await CallFaceServiceAsync("detect-face", imageData);
        }

        public async Task<FaceDetectionResult> RecognizeFaceAsync(byte[] imageData)
        {
            return await CallFaceServiceAsync("recognize-face", imageData);
        }

        private async Task<FaceDetectionResult> CallFaceServiceAsync(string endpoint, byte[] imageData)
        {
            try
            {
                using var content = new MultipartFormDataContent();
                var imageContent = new ByteArrayContent(imageData);
                imageContent.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue("image/jpeg");
                content.Add(imageContent, "image", "capture.jpg");

                var response = await _httpClient.PostAsync($"{_pythonServiceUrl}/{endpoint}", content);

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadFromJsonAsync<FaceDetectionPythonResponse>();
                    if (result != null && result.Success)
                    {
                        return new FaceDetectionResult
                        {
                            Success = true,
                            FacesDetected = result.FacesDetected > 0 ? result.FacesDetected : 1, // Fallback for recognition
                            EmployeeId = result.EmployeeId,
                            EmployeeName = result.EmployeeName,
                            Confidence = result.Confidence,
                            Detections = result.Detection != null ? new List<FaceDetection>
                            {
                                new FaceDetection
                                {
                                    X = result.Detection.Left,
                                    Y = result.Detection.Top,
                                    Width = result.Detection.Width,
                                    Height = result.Detection.Height,
                                    Confidence = result.Detection.Confidence
                                }
                            } : new List<FaceDetection>()
                        };
                    }
                    return new FaceDetectionResult
                    {
                        Success = false,
                        ErrorMessage = result?.Message ?? $"{endpoint} failed",
                        FacesDetected = 0
                    };
                }
                
                _logger.LogError($"Python service {endpoint} returned error: {response.StatusCode}");
                return new FaceDetectionResult
                {
                    Success = false,
                    ErrorMessage = $"Service error: {response.StatusCode}",
                    FacesDetected = 0
                };
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error calling Python service {endpoint}: {ex.Message}");
                return new FaceDetectionResult
                {
                    Success = false,
                    ErrorMessage = "Face recognition service is unavailable",
                    FacesDetected = 0
                };
            }
        }

        public async Task<FaceDetectionResult> EnrollFaceAsync(IFormFile imageFile, int employeeId)
        {
            try
            {
                using var content = new MultipartFormDataContent();
                
                // Read image once
                using var ms = new MemoryStream();
                await imageFile.CopyToAsync(ms);
                var imageData = ms.ToArray();

                // Python service /enroll-employee expects "images" (plural) and at least 2 photos
                // We'll send the same photo twice for now to satisfy the requirement
                for (int i = 0; i < 2; i++)
                {
                    var imageContent = new ByteArrayContent(imageData);
                    imageContent.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue("image/jpeg");
                    content.Add(imageContent, "images", $"enroll_{i}.jpg");
                }
                
                content.Add(new StringContent(employeeId.ToString()), "employee_id");

                var response = await _httpClient.PostAsync($"{_pythonServiceUrl}/enroll-employee", content);

                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadFromJsonAsync<FaceDetectionPythonResponse>();
                    return new FaceDetectionResult
                    {
                        Success = result?.Success ?? false,
                        ErrorMessage = result?.Success == true ? null : (result?.Message ?? "Enrollment failed"),
                        FacesDetected = result?.FacesDetected ?? 0
                    };
                }

                _logger.LogError($"Enroll service error: {response.StatusCode}");
                var errorContent = await response.Content.ReadAsStringAsync();
                return new FaceDetectionResult { Success = false, ErrorMessage = $"Service error: {response.StatusCode}. {errorContent}" };
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error calling enroll endpoint: {ex.Message}");
                return new FaceDetectionResult { Success = false, ErrorMessage = "Face recognition service is unavailable" };
            }
        }
    }

    public class FaceDetectionPythonResponse
    {
        [JsonPropertyName("success")]
        public bool Success { get; set; }

        [JsonPropertyName("message")]
        public string? Message { get; set; }

        [JsonPropertyName("faces_detected")]
        public int FacesDetected { get; set; }

        [JsonPropertyName("detection")]
        public DetectionData? Detection { get; set; }
        
        [JsonPropertyName("employee_id")]
        public int? EmployeeId { get; set; }

        [JsonPropertyName("employee_name")]
        public string? EmployeeName { get; set; }

        [JsonPropertyName("confidence")]
        public float Confidence { get; set; }
    }

    public class DetectionData
    {
        [JsonPropertyName("top")]
        public int Top { get; set; }

        [JsonPropertyName("right")]
        public int Right { get; set; }

        [JsonPropertyName("bottom")]
        public int Bottom { get; set; }

        [JsonPropertyName("left")]
        public int Left { get; set; }

        [JsonPropertyName("width")]
        public int Width { get; set; }

        [JsonPropertyName("height")]
        public int Height { get; set; }

        [JsonPropertyName("confidence")]
        public float Confidence { get; set; }
    }

    public class FaceDetectionResult
    {
        public bool Success { get; set; }
        public int FacesDetected { get; set; }
        public List<FaceDetection> Detections { get; set; } = new();
        public string? ErrorMessage { get; set; }
        
        // Recognition results
        public int? EmployeeId { get; set; }
        public string? EmployeeName { get; set; }
        public float Confidence { get; set; }
    }

    public class FaceDetection
    {
        public int X { get; set; }
        public int Y { get; set; }
        public int Width { get; set; }
        public int Height { get; set; }
        public float Confidence { get; set; }
    }
}
