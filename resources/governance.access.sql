-- Tags, restricted views, and grants. Run after gold.customer_geo exists.
-- Only retail_admin, analyst, and regional_manager receive privileges.
-- customer_rfm stays with admin and analyst. It has no state to filter.
-- Grant USE CATALOG on the workspace catalog to the same three groups.

ALTER TABLE gold.customer_geo ALTER COLUMN customer_zip_code_prefix SET TAGS ('pii' = 'zip_prefix');
ALTER TABLE gold.customer_geo ALTER COLUMN customer_unique_id SET TAGS ('pii' = 'identifier');
ALTER TABLE gold.customer_geo ALTER COLUMN customer_id SET TAGS ('pii' = 'identifier');
ALTER TABLE gold.customer_rfm ALTER COLUMN customer_unique_id SET TAGS ('pii' = 'identifier');

CREATE OR REPLACE VIEW governance.customers_admin
COMMENT 'Retail admins. The ZIP mask still follows the invoker.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE is_account_group_member('retail_admin') OR EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'retail_admin'
    );

CREATE OR REPLACE VIEW governance.customers_analyst
COMMENT 'Analysts and admins. Analysts see a masked ZIP prefix.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE is_account_group_member('retail_admin') OR EXISTS (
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
    );

CREATE OR REPLACE VIEW governance.customers_regional
COMMENT 'Regional managers, limited to states in principal_scope.'
AS
SELECT
  customer_id,
  customer_unique_id,
  customer_state,
  customer_zip_code_prefix
FROM gold.customer_geo
WHERE EXISTS (
      SELECT 1
      FROM governance.principal_scope AS scope
      WHERE scope.principal = current_user()
        AND scope.role = 'regional_manager'
        AND upper(scope.allowed_state) = upper(customer_state)
    );

GRANT USE SCHEMA ON SCHEMA gold TO `retail_admin`;
GRANT USE SCHEMA ON SCHEMA governance TO `retail_admin`;
GRANT EXECUTE ON FUNCTION governance.allow_customer_state TO `retail_admin`;
GRANT EXECUTE ON FUNCTION governance.mask_zip_prefix TO `retail_admin`;
GRANT SELECT ON TABLE gold.daily_sales TO `retail_admin`;
GRANT SELECT ON TABLE gold.seller_delivery TO `retail_admin`;
GRANT SELECT ON TABLE gold.review_trend TO `retail_admin`;
GRANT SELECT ON TABLE gold.product_price_history TO `retail_admin`;
GRANT SELECT ON TABLE gold.customer_geo TO `retail_admin`;
GRANT USE SCHEMA ON SCHEMA gold TO `analyst`;
GRANT USE SCHEMA ON SCHEMA governance TO `analyst`;
GRANT EXECUTE ON FUNCTION governance.allow_customer_state TO `analyst`;
GRANT EXECUTE ON FUNCTION governance.mask_zip_prefix TO `analyst`;
GRANT SELECT ON TABLE gold.daily_sales TO `analyst`;
GRANT SELECT ON TABLE gold.seller_delivery TO `analyst`;
GRANT SELECT ON TABLE gold.review_trend TO `analyst`;
GRANT SELECT ON TABLE gold.product_price_history TO `analyst`;
GRANT SELECT ON TABLE gold.customer_geo TO `analyst`;
GRANT USE SCHEMA ON SCHEMA gold TO `regional_manager`;
GRANT USE SCHEMA ON SCHEMA governance TO `regional_manager`;
GRANT EXECUTE ON FUNCTION governance.allow_customer_state TO `regional_manager`;
GRANT EXECUTE ON FUNCTION governance.mask_zip_prefix TO `regional_manager`;
GRANT SELECT ON TABLE gold.daily_sales TO `regional_manager`;
GRANT SELECT ON TABLE gold.seller_delivery TO `regional_manager`;
GRANT SELECT ON TABLE gold.review_trend TO `regional_manager`;
GRANT SELECT ON TABLE gold.product_price_history TO `regional_manager`;
GRANT SELECT ON TABLE gold.customer_geo TO `regional_manager`;
GRANT SELECT ON TABLE gold.customer_rfm TO `retail_admin`;
GRANT SELECT ON TABLE gold.customer_rfm TO `analyst`;
GRANT SELECT ON TABLE governance.principal_scope TO `retail_admin`;
GRANT SELECT ON VIEW governance.customers_admin TO `retail_admin`;
GRANT SELECT ON VIEW governance.customers_analyst TO `retail_admin`;
GRANT SELECT ON VIEW governance.customers_analyst TO `analyst`;
GRANT SELECT ON VIEW governance.customers_regional TO `regional_manager`;
