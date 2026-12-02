FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Give the Vite build the same session module Django Admin serves.
COPY --from=django /app/staticfiles/ri_system/session-idle.js /backend/ri_system/static/ri_system/session-idle.js
RUN npm run build

FROM nginx:1.28-alpine
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY --from=django /app/staticfiles /usr/share/nginx/django-static
RUN nginx -t
