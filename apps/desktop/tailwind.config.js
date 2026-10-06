/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: '#0a0a0b',
        surface: '#18181b',
        surfaceHighlight: '#27272a',
        primary: '#3b82f6',
        primaryHover: '#60a5fa',
        text: '#f4f4f5',
        textMuted: '#a1a1aa'
      },
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
