module.exports = {
  content: [
    './templates/**/*.html',
    './core/**/*.py',
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#060b14',
          900: '#0a1220',
          800: '#101c30',
          700: '#17263f',
          600: '#223655',
        },
        brand: {
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
        },
        mint: {
          50: '#ecfdf5',
          100: '#d1fae5',
          500: '#10b981',
          600: '#059669',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(15, 23, 42, 0.04), 0 10px 30px -18px rgba(15, 23, 42, 0.25)',
        lift: '0 18px 40px -20px rgba(15, 23, 42, 0.30)',
      },
    },
  },
  plugins: [],
};
