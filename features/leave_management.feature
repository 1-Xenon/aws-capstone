Feature: Army leave management
  Operational leave decisions must be timely, attributable, and visible.

  Scenario: Soldier submits a valid leave request
    Given I am signed in as soldier S1234567A
    When I submit leave from 2026-08-10 through 2026-08-12 for "Family commitment"
    Then the leave request is recorded as "PENDING"

  Scenario: Officer approves pending leave
    Given soldier S1234567A has pending leave
    And I am signed in as officer O7654321B
    When I approve the pending leave with comment "Duty covered"
    Then the leave request is recorded as "APPROVED"

  Scenario: Soldier enters an invalid date range
    Given I am signed in as soldier S1234567A
    When I submit leave from 2026-08-12 through 2026-08-10 for "Family commitment"
    Then I am shown the validation error "End date must be on or after start date"

