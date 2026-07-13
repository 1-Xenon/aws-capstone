Feature: Personnel self-service
  Personnel need accurate contact details and trustworthy assignment visibility.

  Scenario: Soldier updates contact details
    Given I am signed in as soldier S1234567A
    When I change my email to "alex.new@example.test" and phone to "89876543"
    Then my profile shows email "alex.new@example.test"

  Scenario: Soldier views assignment orders
    Given I am signed in as soldier S1234567A
    When I open my assignment orders
    Then I see assignment order "AO-2026-0042"

  Scenario: Soldier is denied officer functions
    Given I am signed in as soldier S1234567A
    When I open the officer leave queue
    Then access is forbidden

