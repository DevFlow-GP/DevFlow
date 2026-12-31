FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# A placeholder: set-api-url.sh fills in the real address when the container starts.
ENV VITE_API_BASE_URL=__API_BASE_URL__
RUN npm run build

FROM nginx:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=755 set-api-url.sh /docker-entrypoint.d/50-set-api-url.sh
ENV API_BASE_URL=http://localhost:8000
EXPOSE 80
