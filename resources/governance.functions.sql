-- RetailPulse row filter, ZIP mask, and the state assignment table.
-- Run in the RetailPulse catalog before the pipeline publishes gold.customer_geo.
-- The pipeline cannot create these functions.
--
-- Identity functions run as the pipeline owner during a refresh. This script
-- records the current user as retail_admin so that refresh keeps every row.
-- At query time the same functions run as the invoker.
--
-- Groups: retail_admin, analyst, regional_manager.
-- Free Edition has no account API, so principal_scope can carry the same roles.
-- principal must equal current_user(). A regional_manager row needs a state.

CREATE TABLE IF NOT EXISTS governance.principal_scope (
  principal STRING NOT NULL COMMENT 'Workspace user, compared with current_user()',
  role STRING NOT NULL COMMENT 'retail_admin, analyst, or regional_manager',
  allowed_state STRING COMMENT 'Required for regional_manager. Null for the other roles'
) COMMENT 'Who can see customer geography. Empty of a role means deny.';

INSERT INTO governance.principal_scope (principal, role, allowed_state)
SELECT current_user(), 'retail_admin', CAST(NULL AS STRING)
WHERE NOT EXISTS (
  SELECT 1
  FROM governance.principal_scope
  WHERE principal = current_user()
    AND role = 'retail_admin'
);

CREATE OR REPLACE FUNCTION governance.allow_customer_state(customer_state STRING)
RETURNS BOOLEAN
COMMENT 'All states for admin and analyst. Assigned states for a regional manager.'
RETURN
  is_account_group_member('retail_admin') OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'retail_admin'
    )
  OR is_account_group_member('analyst') OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'analyst'
    )
  OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'regional_manager'
        AND upper(scope.allowed_state) = upper(customer_state)
    );

CREATE OR REPLACE FUNCTION governance.mask_zip_prefix(
  zip_prefix STRING,
  customer_state STRING
)
RETURNS STRING
COMMENT 'Clear prefix for admin and an assigned manager. Else masked or *****.'
RETURN CASE
  WHEN zip_prefix IS NULL THEN NULL
  WHEN is_account_group_member('retail_admin') OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'retail_admin'
    ) THEN zip_prefix
  WHEN EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'regional_manager'
        AND upper(scope.allowed_state) = upper(customer_state)
    ) THEN zip_prefix
  WHEN is_account_group_member('analyst') OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'analyst'
    )
    OR is_account_group_member('regional_manager')
    OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'regional_manager'
    )
    THEN CASE
        WHEN length(zip_prefix) <= 2 THEN repeat('*', length(zip_prefix))
        ELSE concat(substr(zip_prefix, 1, 2), repeat('*', length(zip_prefix) - 2))
      END
  ELSE '*****'
END;
