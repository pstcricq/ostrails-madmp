# The values of the chart, read from the environment, under the same names,
# an unset or empty one left out, which the schema of the chart names:
#
#   jq -n -f kubernetes/values.jq | helm upgrade ... -f -
#
# config goes to the ConfigMap, secrets to the Secret.
$ENV | {
  MADMP_IMAGE, MADMP_TAG, INGRESS_CLASS,
  config: {
    STACK_SERVERS,
    DMP_DB_HOST, DMP_DB_PORT, DMP_DB_NAME,
    DSW_CLIENT_URL, DSW_API_URL,
    DSW_DB_HOST, DSW_DB_PORT, DSW_DB_NAME,
    S3_URL, S3_BUCKET
  },
  secrets: {
    DMP_DB_USER, DMP_DB_PASSWORD,
    DMP_API_TEMPLATE_TOKEN, DMP_API_READ_TOKEN, DMP_API_WRITE_TOKEN,
    DSW_ADMIN_USER, DSW_ADMIN_PASSWORD,
    DSW_SECRET, DSW_RSA_PRIVATE_KEY,
    DSW_DB_USER, DSW_DB_PASSWORD,
    S3_USER, S3_PASSWORD
  }
}
| walk(if type == "object" then with_entries(select(.value != null and .value != "")) else . end)
