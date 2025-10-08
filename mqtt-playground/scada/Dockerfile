FROM node:18-alpine

WORKDIR /app

# Copy custom CA certificates first (before any network operations)
COPY ca-certificates.crt /etc/ssl/certs/ca-certificates.crt

# Disable SSL verification for apk operations and install ca-certificates
RUN apk --no-check-certificate update && \
    apk --no-check-certificate add ca-certificates && \
    update-ca-certificates

# Copy package files
COPY package*.json ./

# Install dependencies with updated SSL certificates
RUN npm install

# Copy application code
COPY . .

# Expose port
EXPOSE 3000

# Start the application
CMD ["npm", "start"]