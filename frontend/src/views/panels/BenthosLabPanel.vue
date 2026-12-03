<template>
  <div class="dashboard-panel lab-panel">
    <h3 class="dash-title">实验室结果回填</h3>
    <p class="panel-desc">
      底栖检测文件按「调查站点 + 样号 + 份别（主样/复份）」对上的行才会写回原样；
      同一份文件重复提交不会新增底栖档案，也不会重复累计计数。
    </p>
    <form class="backfill-form" @submit.prevent="submitFile">
      <label class="backfill-field">
        <span>文件名称</span>
        <input v-model="fileName" data-testid="backfill-name" placeholder="如 b52_correction.csv" />
      </label>
      <label class="backfill-field">
        <span>提交人</span>
        <input v-model="submitter" data-testid="backfill-submitter" placeholder="实验员姓名" />
      </label>
      <label class="backfill-field full">
        <span>文件内容（CSV：调查站点,样号,份别,物种名称,个体计数）</span>
        <textarea v-model="content" data-testid="backfill-content" rows="5" spellcheck="false"></textarea>
      </label>
      <div class="page-actions">
        <button class="btn primary" data-testid="backfill-submit" type="submit" :disabled="submitting">
          {{ submitting ? '回填中…' : '提交回填文件' }}
        </button>
      </div>
    </form>
    <p v-if="resultMessage" class="backfill-result" :class="{ duplicated: resultDuplicated }" data-testid="backfill-result">
      {{ resultMessage }}
    </p>

    <h4 class="sub-title">回填文件档案</h4>
    <div class="table-scroll">
      <table class="data-table" data-testid="backfill-files">
        <thead>
          <tr>
            <th>文件编号</th><th>文件名称</th><th>提交人</th><th>提交时间</th>
            <th>总行数</th><th>命中</th><th>变更</th><th>未命中隔离</th><th>签发凭据</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="file in files" :key="file.id">
            <td>{{ file.文件编号 }}</td>
            <td>{{ file.文件名称 }}</td>
            <td>{{ file.提交人 }}</td>
            <td>{{ file.提交时间 }}</td>
            <td>{{ file.总行数 }}</td>
            <td>{{ file.命中数 }}</td>
            <td>{{ file.变更数 }}</td>
            <td>{{ file.未命中数 }}</td>
            <td>{{ (file.签发凭据 || []).join('、') || '—' }}</td>
          </tr>
          <tr v-if="!files.length">
            <td colspan="9" class="empty-state">暂无回填文件，可从上方表单提交检测文件</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h4 class="sub-title">底栖样本档案（含来源历史）</h4>
    <div class="table-scroll">
      <table class="data-table" data-testid="benthos-samples">
        <thead>
          <tr>
            <th>调查站点</th><th>样号</th><th>份别</th><th>物种名称</th><th>个体计数</th><th>来源历史</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="sample in samples" :key="sample.id" :data-testid="`sample-${sample.调查站点}-${sample.样号}-${sample.份别}`">
            <td>{{ sample.调查站点 }}</td>
            <td>{{ sample.样号 }}</td>
            <td>{{ sample.份别 }}</td>
            <td>{{ sample.物种名称 }}</td>
            <td>{{ sample.个体计数 }}</td>
            <td class="history-cell">
              <span v-for="(event, idx) in sample.来源历史 || []" :key="idx" class="history-tag">
                {{ event.文件编号 }}：{{ event.原物种 ? `${event.原物种}×${event.原计数}→` : '' }}{{ event.新物种 }}×{{ event.新计数 }}
              </span>
            </td>
          </tr>
          <tr v-if="!samples.length">
            <td colspan="6" class="empty-state">暂无底栖样本档案</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="errorMessage" class="error-text">{{ errorMessage }}</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  listBenthosSamples,
  listLabBackfillFiles,
  submitLabBackfill,
} from '@/api/backend-service'

const CSV_TEMPLATE = '调查站点,样号,份别,物种名称,个体计数\n黄海监测站A1,b_52,主样,菲律宾蛤仔,6'

const fileName = ref('b52_correction.csv')
const submitter = ref('周实验')
const content = ref(CSV_TEMPLATE)
const submitting = ref(false)
const resultMessage = ref('')
const resultDuplicated = ref(false)
const errorMessage = ref('')
const files = ref<any[]>([])
const samples = ref<any[]>([])

async function refresh() {
  try {
    const [filePayload, samplePayload] = await Promise.all([
      listLabBackfillFiles(),
      listBenthosSamples(),
    ])
    files.value = filePayload.items
    samples.value = samplePayload.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '回填面板数据读取失败'
  }
}

async function submitFile() {
  submitting.value = true
  resultMessage.value = ''
  errorMessage.value = ''
  try {
    const result = await submitLabBackfill({
      文件名称: fileName.value,
      提交人: submitter.value,
      文件内容: content.value,
    })
    resultDuplicated.value = Boolean(result.重复)
    resultMessage.value = result.message || (result.ok ? '回填完成' : '回填失败')
    if (result.ok) await refresh()
  } catch (error) {
    resultMessage.value = error instanceof Error ? error.message : '回填提交失败'
  } finally {
    submitting.value = false
  }
}

onMounted(refresh)

defineExpose({ refresh })
</script>

<style scoped>
.lab-panel {
  background: linear-gradient(135deg, #eef7f0 0%, #f4faf6 100%);
  border: 1px solid #c4e0cd;
}
.panel-desc {
  margin: 0 0 10px;
  font-size: 12px;
  color: #4f6b58;
}
.backfill-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(180px, 1fr));
  gap: 8px 12px;
  margin-bottom: 8px;
}
.backfill-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #3d5546;
}
.backfill-field.full {
  grid-column: 1 / -1;
}
.backfill-field input,
.backfill-field textarea {
  border: 1px solid #b7d3c0;
  border-radius: 4px;
  padding: 6px 8px;
  font-size: 13px;
  font-family: inherit;
  background: #fff;
}
.backfill-field textarea {
  font-family: 'SFMono-Regular', Consolas, monospace;
  resize: vertical;
}
.backfill-result {
  margin: 6px 0 0;
  padding: 8px 10px;
  border-radius: 4px;
  background: #e8f8f0;
  border: 1px solid #2ecc71;
  color: #1e8449;
  font-size: 13px;
}
.backfill-result.duplicated {
  background: #fef5e7;
  border-color: #f39c12;
  color: #b9770e;
}
.sub-title {
  margin: 14px 0 6px;
  font-size: 13px;
  color: #1a5276;
}
.history-cell {
  max-width: 320px;
}
.history-tag {
  display: inline-block;
  background: #eef7f0;
  color: #2d6a4f;
  border: 1px solid #c4e0cd;
  font-size: 10px;
  padding: 1px 5px;
  margin: 1px 2px;
  border-radius: 3px;
  white-space: nowrap;
}
</style>
