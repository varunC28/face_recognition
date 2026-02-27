using Microsoft.EntityFrameworkCore;
using HRMS.FaceDetection.Models;

namespace HRMS.FaceDetection.Data
{
    public class AppDbContext : DbContext
    {
        public AppDbContext(DbContextOptions<AppDbContext> options) : base(options) { }

        public DbSet<Employee> Employees { get; set; } = null!;
        public DbSet<Attendance> Attendance { get; set; } = null!;

        protected override void OnModelCreating(ModelBuilder modelBuilder)
        {
            base.OnModelCreating(modelBuilder);

            // employees table
            modelBuilder.Entity<Employee>(e =>
            {
                e.ToTable("employees");
                e.HasKey(x => x.EmployeeId);
                e.Property(x => x.EmployeeId).HasColumnName("employee_id");
                e.Property(x => x.FirstName).HasColumnName("first_name");
                e.Property(x => x.LastName).HasColumnName("last_name");
                e.Property(x => x.Email).HasColumnName("email");
                e.Property(x => x.Phone).HasColumnName("phone");
                e.Property(x => x.Department).HasColumnName("department");
                e.Property(x => x.CreatedAt).HasColumnName("created_at");
            });

            // attendance table
            // Links to 'employees' table via employee_id (1:M relationship)
            modelBuilder.Entity<Attendance>(a =>
            {
                a.ToTable("attendance");
                a.HasKey(x => x.AttendanceId);
                a.Property(x => x.AttendanceId).HasColumnName("attendance_id");
                a.Property(x => x.EmployeeId).HasColumnName("employee_id");
                a.Property(x => x.CheckInTime).HasColumnName("check_in_time");
                a.Property(x => x.CheckOutTime).HasColumnName("check_out_time");
                a.Property(x => x.FaceMatchConfidence).HasColumnName("face_match_confidence");
                a.Property(x => x.ImagePath).HasColumnName("image_path");
                a.Property(x => x.IsVerified).HasColumnName("is_verified");
                a.Property(x => x.CreatedAt).HasColumnName("created_at");

                // Fluent API Relationship Mapping
                a.HasOne(x => x.Employee)
                 .WithMany(e => e.AttendanceRecords)
                 .HasForeignKey(x => x.EmployeeId);
            });
        }
    }
}