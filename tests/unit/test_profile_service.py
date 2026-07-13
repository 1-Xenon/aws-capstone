import pytest

from portal.services.profile import ProfileService, ProfileValidationError


class RecordingProfiles:
    def __init__(self):
        self.saved = None

    def update(self, service_number, **changes):
        self.saved = (service_number, changes)
        return changes


@pytest.mark.unit
def test_profile_update_normalises_email_and_phone():
    repository = RecordingProfiles()
    result = ProfileService(repository).update_contact(
        "S1234567A", " ALEX.TAN@EXAMPLE.TEST ", " 8123 4567 "
    )
    assert result["email"] == "alex.tan@example.test"
    assert result["phone"] == "81234567"


@pytest.mark.unit
def test_profile_rejects_invalid_email():
    with pytest.raises(ProfileValidationError, match="email"):
        ProfileService(RecordingProfiles()).update_contact(
            "S1234567A", "not-an-email", "81234567"
        )


@pytest.mark.unit
def test_profile_rejects_invalid_phone():
    with pytest.raises(ProfileValidationError, match="phone"):
        ProfileService(RecordingProfiles()).update_contact(
            "S1234567A", "alex@example.test", "123"
        )

