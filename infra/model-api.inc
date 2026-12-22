location ^~ /ai-dev/ {
    if ($request_method != POST) { return 405; }
    client_max_body_size 128k;
    client_body_buffer_size 132k;
    client_body_timeout 10s;
    access_log off;
    proxy_pass_request_headers off;
    proxy_set_header Host model-only;
    proxy_set_header Content-Type application/json;
    proxy_set_header X-Answerly-Time $http_x_answerly_time;
    proxy_set_header X-Answerly-Nonce $http_x_answerly_nonce;
    proxy_set_header X-Answerly-Sign $http_x_answerly_sign;
    proxy_buffering off;
    proxy_read_timeout 130s;
    proxy_pass http://unix:/etc/nginx/conf.d/answerly-models/run/api.sock;
}
