/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: '#141517',
        surface: '#1c1e21',
        surfaceHighlight: '#292c31',
        primary: '#3b82f6',
        primaryHover: '#60a5fa',
        text: '#e2e8f0',
        textMuted: '#94a3b8',
        border: '#292c31'
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
