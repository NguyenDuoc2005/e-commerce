<template>
  <div>
    <NavBar />
    <nav v-if="chatbotEnabled" class="assistant-entry" aria-label="Trợ lý tự động">
      <router-link to="/tro-ly-mua-sam">✦ Trợ lý mua sắm</router-link>
      <span>Tìm sản phẩm theo màu, cỡ và ngân sách</span>
    </nav>

    <div>
      <router-view />
    </div>

    <BottomFooter />
  </div>
</template>

<script setup lang="ts">
import NavBar from '@/components/custom/layouts/NavBar.vue'
import BottomFooter from '@/components/custom/layouts/BottomFooter.vue'
import { chatbotEnabled } from '@/services/chatbot/flags'
</script>

<style scoped>
.assistant-entry { display: flex; justify-content: center; flex-wrap: wrap; gap: 16px;
  padding: 10px 16px; background: #fcf4f5; font-size: 13px; color: #78646a; }
.assistant-entry a { color: #a12e42; text-decoration: none; font-weight: 600; }
</style>
