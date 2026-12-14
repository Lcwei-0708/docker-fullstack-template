#!/bin/sh

# Set timezone
if [ -n "$TZ" ]; then
  ln -sf "/usr/share/zoneinfo/$TZ" /etc/localtime
  echo "$TZ" > /etc/timezone
else
  # Default timezone
  ln -sf "/usr/share/zoneinfo/UTC" /etc/localtime
  echo "UTC" > /etc/timezone
fi

# Create log directory if it doesn't exist
mkdir -p /var/log/nginx

LOG_LOCAL_RETENTION_DAYS="${LOG_LOCAL_RETENTION_DAYS:-7}"
if [ -f /etc/logrotate.d/nginx ]; then
  # Bind-mounted file: sed -i renames a temp file over the mount and fails with EBUSY.
  sed "s/^    rotate .*/    rotate ${LOG_LOCAL_RETENTION_DAYS}/" /etc/logrotate.d/nginx > /tmp/nginx.logrotate
  cat /tmp/nginx.logrotate > /etc/logrotate.d/nginx
  rm -f /tmp/nginx.logrotate
fi

# Set correct permissions and ownership for all nginx-related directories and files
chown -R root:root /var/log/nginx /etc/logrotate.d /var/lib/logrotate
chmod 755 /var/log/nginx /etc/logrotate.d /var/lib/logrotate

# Ensure log file exists with correct permissions
touch /var/log/nginx/nginx.log
chown root:root /var/log/nginx/nginx.log /etc/logrotate.d/nginx
chmod 644 /var/log/nginx/nginx.log /etc/logrotate.d/nginx

# Overwrite /etc/crontab with correct content and logrotate job
cat > /etc/crontab <<EOF
SHELL=/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
TZ=${TZ}

0 0 * * * root /usr/sbin/logrotate -f -v /etc/logrotate.conf > /tmp/logrotate_cron.log 2>&1
EOF

# Start cron service
service cron start

# Auto-create whitelist.conf from example on first run (nginx/whitelist.conf on host).
# If a directory exists at that path (common Docker bind-mount mistake), replace it.
WHITELIST_PATH=/etc/nginx/host/whitelist.conf
WHITELIST_EXAMPLE=/etc/nginx/host/whitelist.conf.example
if [ -d "$WHITELIST_PATH" ]; then
    echo "WARNING: $WHITELIST_PATH is a directory; replacing with file from example"
    rm -rf "$WHITELIST_PATH"
fi
if [ -f "$WHITELIST_EXAMPLE" ] && [ ! -f "$WHITELIST_PATH" ]; then
    cp "$WHITELIST_EXAMPLE" "$WHITELIST_PATH"
fi

# Process all template files
# Clear old generated configs so removed or renamed templates do not linger
rm -f /etc/nginx/custom.d/*.conf
for template in /etc/nginx/templates/*.conf; do
    if [ -f "$template" ]; then
        filename=$(basename "$template")
        gomplate -f "$template" -o "/etc/nginx/custom.d/${filename}"
    fi
done

# Start nginx
exec nginx -g 'daemon off;'
