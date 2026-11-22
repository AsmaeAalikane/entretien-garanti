/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#0A172C',
          900: '#0E1E38',
          850: '#112340',
          800: '#142F59',
          700: '#19365F',
          600: '#22467A',
        },
        purple: {
          primary: '#6655F5',
          dark: '#5242E0',
          light: '#EAF0FF',
          tint: '#F0EEFF',
          border: '#D8D4FD',
        },
        surface: {
          bg: '#F6F8FC',
          card: '#FFFFFF',
          border: '#D8E2F0',
          borderLight: '#E8EFF8',
        },
        content: {
          primary: '#142746',
          secondary: '#657895',
          muted: '#8E9EB5',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      borderRadius: {
        'card': '12px',
        'badge': '20px',
        'button': '8px',
      },
      boxShadow: {
        'card': '0 2px 8px -2px rgba(20, 39, 70, 0.05), 0 1px 3px -1px rgba(20, 39, 70, 0.03)',
        'card-hover': '0 10px 25px -5px rgba(20, 39, 70, 0.08), 0 4px 6px -2px rgba(20, 39, 70, 0.04)',
        'popup': '0 12px 30px rgba(14, 30, 56, 0.12)',
      }
    },
  },
  plugins: [],
}
