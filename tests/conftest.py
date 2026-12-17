import os

# Purane tests OTP se login karte hain, isliye unke liye OTP mode. PIN ke tests test_pin.py mein alag hain.
os.environ["AUTH_MODE"] = "otp"
os.environ["ALLOW_STAFF_OTP_DEMO"] = "true"   # sirf tests; asli app mein default false