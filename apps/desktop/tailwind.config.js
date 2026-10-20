/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: '#0c0d0e',
        sidebar: '#141416',
        rail: '#0f1011',
        surface: '#18191c',
        surfaceHighlight: '#222327',
        surfaceElevated: '#202125',
        primary: '#2563eb',
        primaryHover: '#3b82f6',
        text: '#f3f4f6',
        textSecondary: '#9ca3af',
        textMuted: '#6b7280',
        border: '#242529',
        borderStrong: '#323338'
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
