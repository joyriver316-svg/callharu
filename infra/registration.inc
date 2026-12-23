# CallHaru public landing page. The regular portal owns /api and /leads.
location = /registration/ { return 308 /registration$is_args$args; }
location = /registration {
    alias /etc/nginx/conf.d/answerly-registration/index.html;
    default_type text/html;
    charset utf-8;
    add_header X-Content-Type-Options nosniff always;
    add_header Cache-Control "no-store" always;
    add_header Referrer-Policy no-referrer always;
    add_header Content-Security-Policy "frame-ancestors 'none'" always;
    add_header Permissions-Policy "microphone=(), camera=(), geolocation=()" always;
}
