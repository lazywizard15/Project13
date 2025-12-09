import pytest
import requests
from uuid import uuid4
from app.models.calculation import Exponentiation 

# ==============================================================================
# Feature 1 Tests: User Profile & Password Change
# ==============================================================================

def test_profile_update_e2e(base_url):
    """E2E: Full flow of updating user profile."""
    # 1. Setup User
    unique_id = str(uuid4())[:8]
    password = "Password123!"
    user_data = {
        "username": f"prof_{unique_id}",
        "email": f"prof_{unique_id}@test.com",
        "password": password,
        "confirm_password": password,  # <--- ADDED THIS
        "first_name": "OldName",
        "last_name": "OldLast"
    }
    # Register
    reg_resp = requests.post(f"{base_url}/auth/register", json=user_data)
    assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"
    
    # 2. Login to get token
    login_resp = requests.post(f"{base_url}/auth/login", json={
        "username": user_data["username"],
        "password": user_data["password"]
    })
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Change Profile
    new_first = "NewName"
    requests.put(f"{base_url}/auth/profile", json={"first_name": new_first}, headers=headers)

    # 4. Verify Update
    update_resp = requests.put(f"{base_url}/auth/profile", json={"last_name": "Check"}, headers=headers)
    assert update_resp.status_code == 200
    assert update_resp.json()["first_name"] == new_first

def test_password_change_security(base_url):
    """Integration: Ensure password change locks out old credentials."""
    # 1. Setup
    unique_id = str(uuid4())[:8]
    username = f"sec_{unique_id}"
    old_pass = "OldPass123!"
    new_pass = "NewPass123!"
    
    requests.post(f"{base_url}/auth/register", json={
        "username": username, 
        "email": f"{username}@test.com", 
        "password": old_pass,
        "confirm_password": old_pass, # <--- ADDED THIS
        "first_name": "T",
        "last_name": "T"
    })
    
    # 2. Login & Change Password
    token = requests.post(f"{base_url}/auth/login", json={"username": username, "password": old_pass}).json()["access_token"]
    requests.put(f"{base_url}/auth/profile", json={"password": new_pass}, headers={"Authorization": f"Bearer {token}"})

    # 3. Verify OLD password fails
    fail_resp = requests.post(f"{base_url}/auth/login", json={"username": username, "password": old_pass})
    assert fail_resp.status_code == 401

    # 4. Verify NEW password works
    success_resp = requests.post(f"{base_url}/auth/login", json={"username": username, "password": new_pass})
    assert success_resp.status_code == 200


# ==============================================================================
# Feature 2 Tests: Additional Calculation (Exponentiation)
# ==============================================================================

def test_exponentiation_logic_unit():
    """Unit: Test the math logic directly (No API/DB)."""
    # This tests the Model logic directly
    calc = Exponentiation(inputs=[2, 3])
    assert calc.get_result() == 8.0  # 2^3
    
    calc_sqrt = Exponentiation(inputs=[9, 0.5])
    assert calc_sqrt.get_result() == 3.0  # 9^0.5

def test_exponentiation_api_integration(base_url):
    """Integration: Test creating the new calculation type via API."""
    # 1. Setup
    unique_id = str(uuid4())[:8]
    password = "Password123!" # <--- Stronger password
    requests.post(f"{base_url}/auth/register", json={
        "username": f"math_{unique_id}", 
        "email": f"math_{unique_id}@test.com", 
        "password": password, 
        "confirm_password": password, # <--- ADDED THIS
        "first_name": "T",
        "last_name": "T"
    })
    login_resp = requests.post(f"{base_url}/auth/login", json={"username": f"math_{unique_id}", "password": password})
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    
    # 2. Create Exponentiation Calculation
    payload = {
        "type": "exponentiation",
        "inputs": [5, 2]
    }
    resp = requests.post(f"{base_url}/calculations", json=payload, headers={"Authorization": f"Bearer {token}"})
    
    # 3. Verify
    assert resp.status_code == 201
    data = resp.json()
    assert data["type"] == "exponentiation"
    assert data["result"] == 25.0