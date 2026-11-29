<template>
  <section class="panel-section">
    <header class="ps-head">
      <div class="ps-head-text">
        <h2 class="ps-title">{{ title }}</h2>
        <p v-if="desc" class="ps-desc">{{ desc }}</p>
      </div>
      <div v-if="$slots.actions" class="ps-actions">
        <slot name="actions" />
      </div>
    </header>
    <div class="ps-body">
      <slot />
    </div>
  </section>
</template>

<script setup lang="ts">
defineProps<{ title: string; desc?: string }>()
</script>

<style scoped>
.panel-section {
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: var(--r-l, 16px);
  background: var(--surface);
}

.panel-section + .panel-section {
  margin-top: 16px;
}

.ps-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.ps-title {
  margin: 0;
  font-size: 15px;
  font-weight: 650;
  letter-spacing: -0.01em;
  color: var(--text);
}

.ps-desc {
  margin: 4px 0 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--text-3);
}

.ps-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

@media (max-width: 640px) {
  .panel-section {
    padding: 16px;
  }
  .ps-head {
    flex-direction: column;
    gap: 10px;
  }
}
</style>
