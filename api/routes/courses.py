from fastapi import APIRouter, HTTPException
from storage import get_repository

router = APIRouter()


@router.get("")
def get_courses():
    """Get a list of all courses from the active repository."""
    return get_repository().list_courses()


@router.get("/{course_id}")
def get_course_details(course_id: int):
    """Get full details of a course including holes, tees, and yardages."""
    course = get_repository().get_course_details(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course
