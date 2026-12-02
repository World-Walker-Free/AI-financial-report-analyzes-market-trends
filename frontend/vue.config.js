module.exports = {
  lintOnSave: false,
  devServer: {
    port: Number(process.env.VUE_APP_DEV_PORT) || 8080,
    proxy: {
      '/api': {
        target: process.env.VUE_APP_API_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true
      }
    }
  }
}
