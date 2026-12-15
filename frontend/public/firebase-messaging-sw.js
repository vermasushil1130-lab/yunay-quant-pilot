// public/firebase-messaging-sw.js
importScripts('https://www.gstatic.com/firebasejs/8.10.1/firebase-app.js');
importScripts('https://www.gstatic.com/firebasejs/8.10.1/firebase-messaging.js');

// Same config yahan bhi daalein
const firebaseConfig = {
  apiKey: "AIzaSy...",
  authDomain: "algo-bot-first-time.firebaseapp.com",
  projectId: "algo-bot-first-time",
  storageBucket: "algo-bot-first-time.appspot.com",
  messagingSenderId: "123456789",
  appId: "1:123456:web:abcd123"
};

firebase.initializeApp(firebaseConfig);
const messaging = firebase.messaging();

messaging.onBackgroundMessage(function(payload) {
  const notificationTitle = payload.notification.title;
  const notificationOptions = {
    body: payload.notification.body,
    icon: '/pwa-192x192.png' // App ka logo jo aapne banaya tha
  };
  self.registration.showNotification(notificationTitle, notificationOptions);
});
