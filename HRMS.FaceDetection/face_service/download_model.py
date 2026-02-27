import urllib.request
import bz2
import os

url = "http://dlib.net/files/shape_predictor_68_face_landmarks.dat.bz2"
zip_path = r"c:\Users\Lenovo_Owner\HRMS_Face\HRMS.FaceDetection\face_service\shape_predictor_68_face_landmarks.dat.bz2"
out_path = r"c:\Users\Lenovo_Owner\HRMS_Face\HRMS.FaceDetection\face_service\shape_predictor_68_face_landmarks.dat"

if os.path.exists(out_path):
    print("Model already exists. Exiting.")
    exit(0)

print(f"Downloading {url} ...")
try:
    urllib.request.urlretrieve(url, zip_path)
    print("Extracting...")
    with bz2.BZ2File(zip_path, 'rb') as source, open(out_path, 'wb') as dest:
        dest.write(source.read())
    os.remove(zip_path)
    print("Done")
except Exception as e:
    print(f"Error: {e}")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    exit(1)
