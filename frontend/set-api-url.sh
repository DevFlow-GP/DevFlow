#!/bin/sh
# nginx's image runs this before it starts. It writes the API's public address into the
# built files, so the same image works everywhere.
sed -i "s|__API_BASE_URL__|${API_BASE_URL}|g" /usr/share/nginx/html/assets/*.js
