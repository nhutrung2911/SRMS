from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Role
from app.auth import verify_password, get_password_hash, create_access_token, get_current_user
from app.schemas import LoginRequest, UpdateProfileRequest, UpdatePasswordRequest
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api", tags=["Auth"])

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )
    if user.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản đã bị khóa"
        )

    user.last_login_at = datetime.utcnow()
    db.commit()

    role_name = user.role.name.lower() if user.role else "staff"
    token = create_access_token(data={"sub": str(user.id), "email": user.email, "role": role_name})

    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role_id": user.role_id,
            "role": role_name,
            "status": user.status
        },
        "token": token
    }

@router.post("/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"message": "Logged out successfully"}

@router.get("/user")
def get_user_profile(current_user: User = Depends(get_current_user)):
    role_name = current_user.role.name.lower() if current_user.role else "staff"
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role_id": current_user.role_id,
        "role": role_name,
        "status": current_user.status,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None
    }

@router.put("/user/profile")
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    old_name = current_user.name
    current_user.name = payload.name
    current_user.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="update",
        subject_type="User",
        subject_id=current_user.id,
        description=f"User {current_user.id} updated profile information",
        metadata={"old_name": old_name, "new_name": payload.name}
    )

    role_name = current_user.role.name.lower() if current_user.role else "staff"
    return {
        "message": "Profile updated successfully",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role_id": current_user.role_id,
            "role": role_name,
            "status": current_user.status
        }
    }

@router.put("/user/password")
def update_password(
    payload: UpdatePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.new_password != payload.new_password_confirmation:
        raise HTTPException(status_code=422, detail="Password confirmation does not match")
    if len(payload.new_password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters")
    if not verify_password(payload.current_password, current_user.password):
        raise HTTPException(status_code=422, detail="The provided current password does not match our records.")

    current_user.password = get_password_hash(payload.new_password)
    current_user.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="update_password",
        subject_type="User",
        subject_id=current_user.id,
        description=f"User {current_user.id} updated their password",
        metadata={}
    )

    return {"message": "Password updated successfully"}
