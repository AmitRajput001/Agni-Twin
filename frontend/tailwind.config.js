/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#f6f4ef',
        line: '#e6e1d6',
        agni: { 50: '#fff4ec', 100: '#ffe4cf', 500: '#f26b1d', 600: '#d9560c', 700: '#b04408' },
      },
      fontFamily: { sans: ['"Segoe UI"', 'Roboto', 'Helvetica Neue', 'Arial', 'system-ui', 'sans-serif'] },
      boxShadow: { soft: '0 1px 2px rgba(28,25,23,.04), 0 4px 16px rgba(28,25,23,.06)', dock: '0 8px 30px rgba(28,25,23,.18)' },
    },
  },
  plugins: [],
}
