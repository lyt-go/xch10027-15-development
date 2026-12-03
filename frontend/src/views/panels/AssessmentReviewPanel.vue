<template>
  <div class="dashboard-panel review-panel">
    <h3 class="dash-title">评估复核（物种回填凭据）</h3>
    <p class="panel-desc">
      重新打开评估详情时，按复核请求所带的物种回填凭据核对参与计算的样本：
      与送审快照一致可继续核验，已被实验室回填改类则需重开；同站复份不因主样改类而退出评估。
    </p>
    <div class="review-bar">
      <label class="review-field">
        <span>评估记录</span>
        <select v-model="selectedId" data-testid="review-select">
          <option v-for="row in rows" :key="row.id" :value="Number(row.id)">
            {{ row.评估编号 || `#${row.id}` }}｜{{ row.评估区域 }}｜{{ row.status }}
          </option>
        </select>
      </label>
      <label class="review-field">
        <span>物种回填凭据（可空）</span>
        <input v-model="credentialCode" data-testid="review-credential" placeholder="如 RF-0001" />
      </label>
      <button class="btn primary" type="button" data-testid="review-open" @click="openReview">
        打开评估详情
      </button>
    </div>

    <template v-if="review">
      <div class="review-head">
        <span class="review-title">
          {{ review.评估.评估编号 }}｜{{ review.评估.评估区域 }}｜{{ review.评估.status }}
        </span>
        <span class="verdict-badge" :class="review.结论 === '需重开' ? 'reopen' : 'ok'" data-testid="review-verdict">
          {{ review.结论 }}
        </span>
        <span class="snapshot-time">快照来源：{{ review.快照来源时间 || '—' }}</span>
      </div>

      <h4 class="sub-title">参与计算的物种（送审快照 vs 当前样本）</h4>
      <div class="table-scroll">
        <table class="data-table" data-testid="review-species">
          <thead>
            <tr>
              <th>样号</th><th>份别</th><th>送审物种</th><th>送审计数</th>
              <th>当前物种</th><th>当前计数</th><th>核对</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, idx) in review.参与计算的物种" :key="idx"
                :class="{ mismatch: !item.是否一致 }">
              <td>{{ item.样号 }}</td>
              <td>{{ item.份别 }}</td>
              <td>{{ item.送审物种 }}</td>
              <td>{{ item.送审计数 }}</td>
              <td>{{ item.当前物种 }}</td>
              <td>{{ item.当前计数 }}</td>
              <td>{{ item.是否一致 ? '一致' : '已改类' }}</td>
            </tr>
            <tr v-if="!review.参与计算的物种.length">
              <td colspan="7" class="empty-state">该评估尚未形成计算快照</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h4 class="sub-title">物种回填凭据核对</h4>
      <div class="table-scroll">
        <table class="data-table" data-testid="review-credentials">
          <thead>
            <tr>
              <th>凭据编号</th><th>样号</th><th>份别</th><th>送审值</th><th>回填值</th>
              <th>来源文件</th><th>凭据状态</th><th>核对结果</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="cred in review.凭据核对" :key="cred.凭据编号">
              <td>{{ cred.凭据编号 }}</td>
              <td>{{ cred.样号 }}</td>
              <td>{{ cred.份别 }}</td>
              <td>{{ cred.送审物种 }}×{{ cred.送审计数 }}</td>
              <td>{{ cred.回填物种 }}×{{ cred.回填补数 }}</td>
              <td>{{ cred.来源文件编号 }}</td>
              <td>{{ cred.status }}</td>
              <td>
                <span class="verdict-badge small" :class="cred.核对结果 === '需重开' ? 'reopen' : 'ok'">
                  {{ cred.核对结果 }}
                </span>
              </td>
            </tr>
            <tr v-if="!review.凭据核对.length">
              <td colspan="8" class="empty-state">暂无物种回填凭据</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h4 class="sub-title">同站复份原值</h4>
      <div class="table-scroll">
        <table class="data-table" data-testid="review-replicates">
          <thead>
            <tr>
              <th>样号</th><th>份别</th><th>送审原值</th><th>当前值</th><th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(rep, idx) in review.同站复份" :key="idx">
              <td>{{ rep.样号 }}</td>
              <td>{{ rep.份别 }}</td>
              <td>{{ rep.送审物种 }}×{{ rep.送审计数 }}</td>
              <td>{{ rep.当前物种 }}×{{ rep.当前计数 }}</td>
              <td>{{ rep.状态 }}</td>
            </tr>
            <tr v-if="!review.同站复份.length">
              <td colspan="5" class="empty-state">快照中无复份样本</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="eligibility" :class="{ blocked: !review.审批资格.可复核通过 }" data-testid="review-eligibility">
        审批资格：{{ review.审批资格.可复核通过 ? '具备，可复核通过' : '不具备' }}——{{ review.审批资格.原因 }}
      </p>

      <details v-if="review.快照历史?.length" class="snapshot-history">
        <summary>历史快照（{{ review.快照历史.length }}）</summary>
        <div v-for="(snap, sidx) in review.快照历史" :key="sidx" class="snapshot-block">
          <span class="snapshot-time">来源时间：{{ snap.来源时间 }}</span>
          <span v-for="(s, i) in snap.样本" :key="i" class="history-tag">
            {{ s.样号 }}({{ s.份别 }}) {{ s.物种名称 }}×{{ s.个体计数 }}
          </span>
        </div>
      </details>
    </template>
    <p v-if="errorMessage" class="error-text">{{ errorMessage }}</p>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

import { loadAssessmentReview } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ rows: EntryRow[] }>()

const selectedId = ref<number | null>(null)
const credentialCode = ref('')
const review = ref<any>(null)
const errorMessage = ref('')

function defaultSelect() {
  if (selectedId.value && props.rows.some((row) => Number(row.id) === selectedId.value)) return
  const reviewing = props.rows.find((row) => row.status === '已评估')
  selectedId.value = Number((reviewing ?? props.rows[0])?.id ?? 0) || null
}

async function openReview() {
  if (!selectedId.value) return
  errorMessage.value = ''
  try {
    review.value = await loadAssessmentReview(selectedId.value, credentialCode.value.trim() || undefined)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '评估复核详情读取失败'
  }
}

watch(
  () => props.rows,
  () => {
    defaultSelect()
    if (review.value) void openReview()
  },
  { immediate: true, deep: true },
)
</script>

<style scoped>
.review-panel {
  background: linear-gradient(135deg, #fdf3e7 0%, #fef9f2 100%);
  border: 1px solid #edd9b8;
}
.panel-desc {
  margin: 0 0 10px;
  font-size: 12px;
  color: #6b5a3e;
}
.review-bar {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.review-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #5a4a30;
}
.review-field select,
.review-field input {
  border: 1px solid #e0cba4;
  border-radius: 4px;
  padding: 6px 8px;
  font-size: 13px;
  background: #fff;
  min-width: 220px;
}
.review-head {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  margin: 8px 0;
}
.review-title {
  font-weight: 700;
  color: #7c5a1e;
}
.snapshot-time {
  font-size: 11px;
  color: #98805a;
}
.verdict-badge {
  padding: 2px 10px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 700;
}
.verdict-badge.ok {
  background: #e8f8f0;
  color: #1e8449;
  border: 1px solid #2ecc71;
}
.verdict-badge.reopen {
  background: #fde8e8;
  color: #c0392b;
  border: 1px solid #e74c3c;
}
.verdict-badge.small {
  font-size: 11px;
  padding: 1px 8px;
}
.sub-title {
  margin: 12px 0 6px;
  font-size: 13px;
  color: #7c5a1e;
}
tr.mismatch td {
  background: #fdf1ec;
  color: #a04000;
}
.eligibility {
  margin: 12px 0 0;
  padding: 8px 10px;
  border-radius: 4px;
  background: #e8f8f0;
  border: 1px solid #2ecc71;
  color: #1e8449;
  font-size: 13px;
}
.eligibility.blocked {
  background: #fde8e8;
  border-color: #e74c3c;
  color: #c0392b;
}
.snapshot-history {
  margin-top: 10px;
  font-size: 12px;
  color: #6b5a3e;
}
.snapshot-block {
  margin-top: 6px;
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  align-items: center;
}
.history-tag {
  display: inline-block;
  background: #fdf6ec;
  color: #8a6d3b;
  border: 1px solid #edd9b8;
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 3px;
  white-space: nowrap;
}
</style>
