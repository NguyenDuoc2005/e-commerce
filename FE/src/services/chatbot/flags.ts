// --mode is explicit; neither query parameters nor saved browser state can enable demo.
export const chatbotDemoEnabled = import.meta.env.DEV &&
  import.meta.env.MODE === 'chatbot-demo' &&
  ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)

export const chatbotEnabled = import.meta.env.VITE_CHATBOT_ENABLED === 'true'
