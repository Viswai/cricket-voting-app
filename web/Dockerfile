# Web image: nginx serving the HTML/CSS/JS and proxying /api to the API.
FROM nginx:1.31.11-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
# Copy only the site files (not this Dockerfile or nginx.conf) into the web root.
COPY index.html vote.html style.css common.js index.js vote.js /usr/share/nginx/html/

EXPOSE 80
