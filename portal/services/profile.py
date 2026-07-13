import re


class ProfileValidationError(ValueError):
    pass


class ProfileService:
    EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    PHONE = re.compile(r"^[0-9+]{8,15}$")

    def __init__(self, repository):
        self.repository = repository

    def update_contact(self, service_number: str, email: str, phone: str):
        email = email.strip().lower()
        phone = phone.replace(" ", "").replace("-", "")
        if not self.EMAIL.fullmatch(email):
            raise ProfileValidationError("A valid email address is required")
        if not self.PHONE.fullmatch(phone):
            raise ProfileValidationError("A valid phone number is required")
        return self.repository.update(service_number, email=email, phone=phone)
