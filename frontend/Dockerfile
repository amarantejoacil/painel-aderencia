# Requer dist/ gerado antes do build (veja scripts/deploy.ps1 ou npm run build em frontend/).
FROM nginx:alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY dist /usr/share/nginx/html

EXPOSE 80
