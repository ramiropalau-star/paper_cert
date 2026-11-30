## ADDED Requirements

### Requirement: Privileged accounts are protected from non-superuser admins

An admin who is not a superuser SHALL NOT view the edit form for, change the role or active state of, change the email of, or reset the password of a superuser or staff account. Such attempts SHALL be denied with HTTP 403, leave the account unchanged, and be logged with the actor and target. Superusers SHALL keep full control.

#### Scenario: Group admin cannot reset a superuser password
- **WHEN** a user with the admin role but without superuser status submits a new password for a superuser
- **THEN** the request is denied with HTTP 403
- **AND** the superuser's password is unchanged

#### Scenario: Group admin cannot deactivate a superuser
- **WHEN** a user with the admin role but without superuser status submits the edit form deactivating a superuser
- **THEN** the request is denied with HTTP 403
- **AND** the superuser remains active

#### Scenario: Group admin cannot open a staff account's edit form
- **WHEN** a user with the admin role but without superuser status opens the edit page of a staff account
- **THEN** the response is HTTP 403

#### Scenario: Edit link is hidden for protected accounts
- **WHEN** a non-superuser admin views the user list
- **THEN** superuser and staff rows show no edit action

#### Scenario: Superuser can manage another superuser
- **WHEN** a superuser resets the password of another superuser
- **THEN** the password is updated

#### Scenario: Group admin can still manage regular users
- **WHEN** a non-superuser admin changes the role of a reviewer who is neither superuser nor staff
- **THEN** the change is saved
