/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        dark: {
          950: '#0b0e14',
          900: '#111722',
          850: '#151d2c',
          800: '#1b2436',
          700: '#26334a',
          600: '#384966',
        },
        trade: {
          bull: '#10b981',
          bullHover: '#059669',
          bullSoft: 'rgba(16, 185, 129, 0.12)',
          bear: '#ef4444',
          bearHover: '#dc2626',
          bearSoft: 'rgba(239, 68, 68, 0.12)',
          accent: '#3b82f6',
          gold: '#f59e0b',
          btc: '#f7931a',
        }
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
