import { useState, useEffect, useCallback } from 'react';
import {
  SUPPORTED_LANGUAGES,
  lookupPhrase,
  type AppLanguage,
  type LanguageMeta,
} from './locales';

export type { AppLanguage, LanguageMeta };
export { SUPPORTED_LANGUAGES, lookupPhrase };

export type NumberFormatMode = 'compact' | 'full';
export type DefaultDateRange = '7_days' | '30_days' | '90_days';

export interface UserPreferences {
  language: AppLanguage;
  numberFormat: NumberFormatMode;
  defaultRange: DefaultDateRange;
  compactSidebar: boolean;
}

const PREFS_STORAGE_KEY = 'srms_prefs';
const PREFS_EVENT = 'srms-prefs-changed';

const VALID_LANGS = new Set<AppLanguage>(SUPPORTED_LANGUAGES.map((l) => l.code));

const DEFAULT_PREFS: UserPreferences = {
  language: 'en',
  numberFormat: 'compact',
  defaultRange: '30_days',
  compactSidebar: false,
};

export function getPreferences(): UserPreferences {
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return DEFAULT_PREFS;
    const parsed = JSON.parse(raw);
    return {
      language: VALID_LANGS.has(parsed.language) ? parsed.language : 'en',
      numberFormat: parsed.numberFormat === 'full' ? 'full' : 'compact',
      defaultRange: ['7_days', '30_days', '90_days'].includes(parsed.defaultRange)
        ? parsed.defaultRange
        : '30_days',
      compactSidebar: Boolean(parsed.compactSidebar),
    };
  } catch {
    return DEFAULT_PREFS;
  }
}

export function updatePreferences(patch: Partial<UserPreferences>): UserPreferences {
  const next = { ...getPreferences(), ...patch };
  localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(next));
  if (typeof document !== 'undefined') {
    document.documentElement.lang = next.language;
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(PREFS_EVENT, { detail: next }));
  }
  return next;
}

type KeyRow = Record<AppLanguage, string>;

const KEY_DICTIONARY: Record<string, KeyRow> = {
  'nav.group.overview': {
    en: 'Overview', vi: 'Tổng quan', zh: '总览', ja: '概要', ko: '개요', th: 'ภาพรวม', id: 'Ringkasan', fr: 'Vue d’ensemble', es: 'Resumen', de: 'Übersicht',
  },
  'nav.group.analytics': {
    en: 'Analytics', vi: 'Phân tích', zh: '数据分析', ja: '分析', ko: '분석', th: 'การวิเคราะห์', id: 'Analitik', fr: 'Analytique', es: 'Analítica', de: 'Analysen',
  },
  'nav.group.commerce': {
    en: 'Commerce', vi: 'Thương mại', zh: '商务管理', ja: 'コマース', ko: '커머스', th: 'การค้า', id: 'Niaga', fr: 'Commerce', es: 'Comercio', de: 'Handel',
  },
  'nav.group.operations': {
    en: 'Operations', vi: 'Vận hành', zh: '运营管理', ja: 'オペレーション', ko: '운영 관리', th: 'ปฏิบัติการ', id: 'Operasional', fr: 'Opérations', es: 'Operaciones', de: 'Betrieb',
  },
  'nav.group.optimization': {
    en: 'Optimization', vi: 'Tối ưu hoá', zh: '智能优化', ja: '最適化', ko: '최적화', th: 'การเพิ่มประสิทธิภาพ', id: 'Optimasi', fr: 'Optimisation', es: 'Optimización', de: 'Optimierung',
  },
  'nav.group.workspace': {
    en: 'Workspace', vi: 'Hệ thống', zh: '工作空间', ja: 'ワークスペース', ko: '워크스페이스', th: 'เวิร์กสเปซ', id: 'Ruang Kerja', fr: 'Espace', es: 'Espacio', de: 'Arbeitsbereich',
  },
  'nav.dashboard': {
    en: 'Overview', vi: 'Tổng quan', zh: '经营总览', ja: '概要', ko: '대시보드', th: 'ภาพรวม', id: 'Ringkasan', fr: 'Vue d’ensemble', es: 'Resumen', de: 'Übersicht',
  },
  'nav.revenue': {
    en: 'Revenue & Margin', vi: 'Doanh thu & Lãi ròng', zh: '营收与净利', ja: '売上と純利益', ko: '매출 및 순이익', th: 'รายได้และกำไรสุทธิ', id: 'Pendapatan & Margin', fr: 'Revenus et marges', es: 'Ingresos y margen', de: 'Umsatz & Marge',
  },
  'nav.forecast': {
    en: 'Sales Forecast', vi: 'Dự báo doanh số', zh: '销售预测', ja: '売上予測', ko: '매출 예측', th: 'พยากรณ์ยอดขาย', id: 'Proyeksi Penjualan', fr: 'Prévisions', es: 'Pronóstico', de: 'Umsatzprognose',
  },
  'nav.orders': {
    en: 'Orders', vi: 'Đơn hàng', zh: '订单管理', ja: '注文管理', ko: '주문 관리', th: 'คำสั่งซื้อ', id: 'Pesanan', fr: 'Commandes', es: 'Pedidos', de: 'Bestellungen',
  },
  'nav.products': {
    en: 'Catalog', vi: 'Danh mục SKU', zh: '商品目录', ja: '商品カタログ', ko: '상품 카탈로그', th: 'แคตตาล็อกสินค้า', id: 'Katalog Produk', fr: 'Catalogue', es: 'Catálogo', de: 'Katalog',
  },
  'nav.productsAnalytics': {
    en: 'SKU Performance', vi: 'Hiệu suất sản phẩm', zh: '单品表现', ja: 'SKU実績', ko: 'SKU 성과', th: 'ประสิทธิภาพ SKU', id: 'Kinerja SKU', fr: 'Performance SKU', es: 'Rendimiento SKU', de: 'SKU-Leistung',
  },
  'nav.customers': {
    en: 'Customers (RFM)', vi: 'Khách hàng (RFM)', zh: '客户分层 (RFM)', ja: '顧客分析 (RFM)', ko: '고객 (RFM)', th: 'ลูกค้า (RFM)', id: 'Pelanggan (RFM)', fr: 'Clients (RFM)', es: 'Clientes (RFM)', de: 'Kunden (RFM)',
  },
  'nav.inventory': {
    en: 'Inventory', vi: 'Kho vận', zh: '库存管理', ja: '在庫管理', ko: '재고 관리', th: 'คลังสินค้า', id: 'Inventaris', fr: 'Inventaire', es: 'Inventario', de: 'Bestand',
  },
  'nav.promotions': {
    en: 'Campaigns', vi: 'Chiến dịch KM', zh: '促销活动', ja: 'キャンペーン', ko: '프로모션', th: 'แคมเปญโปรโมชัน', id: 'Kampanye Promo', fr: 'Campagnes', es: 'Campañas', de: 'Kampagnen',
  },
  'nav.recommendations': {
    en: 'Recommendations', vi: 'Đề xuất hành động', zh: '优化建议', ja: '推奨アクション', ko: '최적화 제안', th: 'คำแนะนำเชิงรุก', id: 'Rekomendasi', fr: 'Recommandations', es: 'Recomendaciones', de: 'Empfehlungen',
  },
  'nav.insights': {
    en: 'Margin Signals', vi: 'Tín hiệu biên lãi', zh: '利润信号', ja: 'マージンシグナル', ko: '마진 신호', th: 'สัญญาณอัตรากำไร', id: 'Sinyal Margin', fr: 'Signaux de marge', es: 'Señales de margen', de: 'Margensignale',
  },
  'nav.activityLogs': {
    en: 'Audit Log', vi: 'Nhật ký kiểm toán', zh: '审计日志', ja: '監査ログ', ko: '감사 로그', th: 'บันทึกตรวจสอบ', id: 'Log Audit', fr: 'Journal d’audit', es: 'Auditoría', de: 'Audit-Protokoll',
  },
  'nav.users': {
    en: 'Team & Roles', vi: 'Nhân sự & Phân quyền', zh: '团队与权限', ja: 'チームと権限', ko: '팀 및 권한', th: 'ทีมและสิทธิ์', id: 'Tim & Peran', fr: 'Équipe et rôles', es: 'Equipo y roles', de: 'Team & Rollen',
  },
  'nav.settings': {
    en: 'Settings', vi: 'Cài đặt', zh: '系统设置', ja: '設定', ko: '설정', th: 'การตั้งค่า', id: 'Pengaturan', fr: 'Paramètres', es: 'Configuración', de: 'Einstellungen',
  },
  'nav.collapse': {
    en: 'Collapse sidebar', vi: 'Thu gọn thanh bên', zh: '收起侧边栏', ja: 'サイドバーを折りたたむ', ko: '사이드바 접기', th: 'ย่อแถบด้านข้าง', id: 'Ciutkan bilah sisi', fr: 'Réduire le menu', es: 'Contraer barra', de: 'Seitenleiste einklappen',
  },
  'nav.subtitle': {
    en: 'SRMS · Revenue Ops', vi: 'SRMS · Quản trị doanh thu', zh: 'SRMS · 营收中台', ja: 'SRMS · 収益管理', ko: 'SRMS · 매출 운영', th: 'SRMS · บริหารรายได้', id: 'SRMS · Operasi Pendapatan', fr: 'SRMS · Opérations revenus', es: 'SRMS · Operaciones', de: 'SRMS · Revenue Ops',
  },

  // TopNav
  'top.searchPlaceholder': {
    en: 'Search orders, SKUs, customers...', vi: 'Tìm đơn hàng, mã SKU, khách hàng...', zh: '搜索订单、SKU、客户...', ja: '注文・SKU・顧客を検索...', ko: '주문, SKU, 고객 검색...', th: 'ค้นหาคำสั่งซื้อ, SKU, ลูกค้า...', id: 'Cari pesanan, SKU, pelanggan...', fr: 'Rechercher commandes, SKU, clients...', es: 'Buscar pedidos, SKU, clientes...', de: 'Bestellungen, SKUs, Kunden suchen...',
  },
  'top.searching': {
    en: 'Searching workspace...', vi: 'Đang tìm kiếm dữ liệu...', zh: '正在搜索工作空间...', ja: '検索中...', ko: '검색 중...', th: 'กำลังค้นหา...', id: 'Mencari data...', fr: 'Recherche en cours...', es: 'Buscando...', de: 'Suche läuft...',
  },
  'top.noResults': {
    en: 'No results found for', vi: 'Không tìm thấy kết quả cho', zh: '未找到匹配结果：', ja: '一致する結果がありません：', ko: '검색 결과 없음:', th: 'ไม่พบผลลัพธ์สำหรับ', id: 'Tidak ada hasil untuk', fr: 'Aucun résultat pour', es: 'Sin resultados para', de: 'Keine Ergebnisse für',
  },
  'top.alerts': {
    en: 'Alerts', vi: 'Thông báo', zh: '运营警报', ja: 'アラート', ko: '알림', th: 'การแจ้งเตือน', id: 'Peringatan', fr: 'Alertes', es: 'Alertas', de: 'Warnungen',
  },
  'top.markAllRead': {
    en: 'Mark all read', vi: 'Đánh dấu đã đọc', zh: '全部标为已读', ja: 'すべて既読にする', ko: '모두 읽음 표시', th: 'ทำเครื่องหมายว่าอ่านแล้ว', id: 'Tandai dibaca semua', fr: 'Tout marquer lu', es: 'Marcar todo leído', de: 'Alle als gelesen',
  },
  'top.noAlerts': {
    en: 'No active operational alerts.', vi: 'Không có cảnh báo vận hành mới.', zh: '当前暂无运营警报。', ja: '現在アクティブなアラートはありません。', ko: '현재 활성 운영 알림이 없습니다.', th: 'ไม่มีการแจ้งเตือนใหม่ในขณะนี้', id: 'Tidak ada peringatan aktif saat ini.', fr: 'Aucune alerte active.', es: 'Sin alertas activas.', de: 'Keine aktiven Warnmeldungen.',
  },
  'top.accountProfile': {
    en: 'Account Profile', vi: 'Hồ sơ tài khoản', zh: '个人账户资料', ja: 'アカウント情報', ko: '계정 프로필', th: 'โปรไฟล์บัญชี', id: 'Profil Akun', fr: 'Profil du compte', es: 'Perfil de cuenta', de: 'Kontoprofil',
  },
  'top.preferences': {
    en: 'Settings & Language', vi: 'Cài đặt & Ngôn ngữ', zh: '设置与界面语言', ja: '設定・言語切替', ko: '설정 및 언어', th: 'การตั้งค่าและภาษา', id: 'Pengaturan & Bahasa', fr: 'Paramètres et langue', es: 'Configuración e idioma', de: 'Einstellungen & Sprache',
  },
  'top.signOut': {
    en: 'Sign Out', vi: 'Đăng xuất', zh: '退出登录', ja: 'サインアウト', ko: '로그아웃', th: 'ออกจากระบบ', id: 'Keluar', fr: 'Déconnexion', es: 'Cerrar sesión', de: 'Abmelden',
  },

  // Dashboard
  'dash.title': {
    en: 'Overview', vi: 'Tổng quan kinh doanh', zh: '经营数据总览', ja: '業績オーバービュー', ko: '비즈니스 개요', th: 'ภาพรวมธุรกิจ', id: 'Ringkasan Bisnis', fr: 'Vue d’ensemble', es: 'Resumen ejecutivo', de: 'Geschäftsübersicht',
  },
  'dash.subtitle': {
    en: 'Real-time revenue, net margin performance, and RFM customer distribution.',
    vi: 'Hiệu suất doanh thu, lợi nhuận ròng thực tế và phân bổ tệp khách hàng RFM.',
    zh: '实时追踪营业额、扣除平台费后的净利润表现与 RFM 客户分布。',
    ja: 'リアルタイムの売上、純利益率、およびRFM顧客分布を監視します。',
    ko: '실시간 매출, 순이익률 성과 및 RFM 고객 분포를 모니터링합니다.',
    th: 'ติดตามรายได้ กำไรสุทธิแบบเรียลไทม์ และการกระจายกลุ่มลูกค้า RFM',
    id: 'Pantau pendapatan real-time, margin bersih, dan segmen pelanggan RFM.',
    fr: 'Revenus en temps réel, performance de marge nette et segments RFM.',
    es: 'Ingresos en tiempo real, margen neto y distribución de clientes RFM.',
    de: 'Echtzeit-Umsatz, Nettomargen-Performance und RFM-Kundenverteilung.',
  },
  'dash.today': {
    en: 'Today', vi: 'Hôm nay', zh: '今日', ja: '今日', ko: '오늘', th: 'วันนี้', id: 'Hari ini', fr: 'Aujourd’hui', es: 'Hoy', de: 'Heute',
  },
  'dash.month': {
    en: 'Month', vi: 'Tháng này', zh: '本月', ja: '今月', ko: '이번 달', th: 'เดือนนี้', id: 'Bulan ini', fr: 'Mois', es: 'Mes', de: 'Monat',
  },
  'dash.year': {
    en: 'Year', vi: 'Năm nay', zh: '本年', ja: '今年', ko: '올해', th: 'ปีนี้', id: 'Tahun ini', fr: 'Année', es: 'Año', de: 'Jahr',
  },
  'dash.exportCsv': {
    en: 'Export CSV', vi: 'Xuất CSV', zh: '导出 CSV', ja: 'CSV出力', ko: 'CSV 내보내기', th: 'ส่งออก CSV', id: 'Ekspor CSV', fr: 'Exporter CSV', es: 'Exportar CSV', de: 'CSV exportieren',
  },
  'dash.kpi.revenue': {
    en: 'Total Revenue', vi: 'Tổng doanh thu', zh: '总营业额', ja: '総売上高', ko: '총매출', th: 'รายได้รวม', id: 'Total Pendapatan', fr: 'Chiffre d’affaires', es: 'Ingresos totales', de: 'Gesamtumsatz',
  },
  'dash.kpi.profit': {
    en: 'Total Profit', vi: 'Tổng lợi nhuận', zh: '总利润', ja: '総利益', ko: '총이익', th: 'กำไรรวม', id: 'Total Laba', fr: 'Profit total', es: 'Beneficio total', de: 'Gesamtgewinn',
  },
  'dash.kpi.margin': {
    en: 'Profit Margin', vi: 'Biên lợi nhuận', zh: '利润率', ja: '利益率', ko: '이익률', th: 'อัตรากำไร', id: 'Margin Laba', fr: 'Marge nette', es: 'Margen de ganancia', de: 'Gewinnmarge',
  },
  'dash.kpi.orders': {
    en: 'Total Orders', vi: 'Tổng đơn hàng', zh: '订单总数', ja: '総注文数', ko: '총 주문 수', th: 'คำสั่งซื้อทั้งหมด', id: 'Total Pesanan', fr: 'Total commandes', es: 'Pedidos totales', de: 'Bestellungen gesamt',
  },
  'dash.kpi.aov': {
    en: 'Average Order Value', vi: 'Giá trị đơn TB (AOV)', zh: '客单价 (AOV)', ja: '平均注文額', ko: '평균 주문 금액', th: 'มูลค่าเฉลี่ยต่อออเดอร์', id: 'Rata-rata Pesanan', fr: 'Panier moyen', es: 'Ticket promedio', de: 'Durchschn. Bestellwert',
  },
  'dash.vsPrev': {
    en: 'vs prev. period', vi: 'so với kỳ trước', zh: '较上周期', ja: '前期比', ko: '전기 대비', th: 'เทียบช่วงก่อน', id: 'vs periode lalu', fr: 'vs période préc.', es: 'vs periodo ant.', de: 'ggü. Vorperiode',
  },
  'dash.noPrior': {
    en: 'No prior data', vi: 'Chưa có kỳ trước', zh: '暂无对比数据', ja: '比較データなし', ko: '이전 데이터 없음', th: 'ไม่มีข้อมูลก่อนหน้า', id: 'Belum ada data', fr: 'Sans historique', es: 'Sin datos previos', de: 'Keine Vorwerte',
  },
  'dash.trendTitle': {
    en: 'Revenue & Net Profit', vi: 'Doanh thu & Lợi nhuận ròng', zh: '营业额与净利润趋势', ja: '売上・純利益トレンド', ko: '매출 및 순이익 추이', th: 'แนวโน้มรายได้และกำไรสุทธิ', id: 'Tren Pendapatan & Laba', fr: 'Revenus et profit net', es: 'Ingresos y beneficio neto', de: 'Umsatz & Nettogewinn',
  },
  'dash.trendSubtitle': {
    en: 'Completed order volume vs. net profit over selected window',
    vi: 'Đối chiếu doanh thu đơn hoàn tất và lãi ròng theo thời gian',
    zh: '所选时间段内的成交营收与净利润走势对比',
    ja: '選択期間における完了注文売上と純利益の推移',
    ko: '선택한 기간의 완료 주문 매출 대비 순이익 추이',
    th: 'เปรียบเทียบยอดขายที่สำเร็จกับกำไรสุทธิตามช่วงเวลา',
    id: 'Volume pesanan selesai vs laba bersih pada periode terpilih',
    fr: 'Volume de commandes terminées vs profit net sur la période',
    es: 'Volumen completado vs beneficio neto en el periodo elegido',
    de: 'Abgeschlossene Bestellungen vs. Nettogewinn im Zeitraum',
  },
  'dash.segmentsTitle': {
    en: 'Customer Segments (RFM)', vi: 'Phân khúc khách hàng (RFM)', zh: '客户分层 (RFM)', ja: '顧客セグメント (RFM)', ko: '고객 세그먼트 (RFM)', th: 'กลุ่มลูกค้า (RFM)', id: 'Segmen Pelanggan (RFM)', fr: 'Segments clients (RFM)', es: 'Segmentos RFM', de: 'Kundensegmente (RFM)',
  },
  'dash.segmentsSubtitle': {
    en: 'Distribution of customer base', vi: 'Tỷ trọng các nhóm khách hàng hiện tại', zh: '当前客户群体占比分布', ja: '顧客ベースの構成比率', ko: '전체 고객 기반 구성비', th: 'สัดส่วนฐานลูกค้าปัจจุบัน', id: 'Distribusi basis pelanggan', fr: 'Répartition de la clientèle', es: 'Distribución de cartera', de: 'Verteilung des Kundenstamms',
  },

  // Copilot
  'copilot.button': {
    en: 'Ask Analyst', vi: 'Trợ lý phân tích', zh: '经营顾问', ja: '分析アシスタント', ko: '수익 분석 비서', th: 'ผู้ช่วยวิเคราะห์', id: 'Tanya Analis', fr: 'Assistant analyse', es: 'Consultar analista', de: 'Analyst fragen',
  },
  'copilot.title': {
    en: 'Revenue Analyst', vi: 'Trợ lý Phân tích Doanh thu', zh: '智能营收分析顾问', ja: '収益アナリスト', ko: '매출 분석 어드바이저', th: 'ผู้เชี่ยวชาญวิเคราะห์รายได้', id: 'Analis Pendapatan', fr: 'Analyste revenus', es: 'Analista de ingresos', de: 'Umsatz-Analyst',
  },
  'copilot.subtitle': {
    en: 'Live Workspace Ledger Query', vi: 'Truy vấn trực tiếp sổ cái cửa hàng', zh: '实时工作空间账本查询', ja: 'ライブ元帳クエリ', ko: '실시간 원장 데이터 질의', th: 'สืบค้นบัญชีร้านค้าแบบสด', id: 'Kueri Buku Besar Langsung', fr: 'Requête directe du grand livre', es: 'Consulta en vivo del libro mayor', de: 'Live-Hauptbuchabfrage',
  },
  'copilot.placeholder': {
    en: 'Ask about margins, fees, SKUs, or cohorts...', vi: 'Hỏi về biên lãi, phí sàn, tồn kho, VIP...', zh: '询问净利、平台佣金、库存或 VIP 客户...', ja: '利益率、手数料、在庫、VIP顧客について質問...', ko: '마진, 수수료, 재고 또는 VIP 코호트 질문...', th: 'ถามเกี่ยวกับกำไร ค่าธรรมเนียม สต็อก หรือ VIP...', id: 'Tanyakan margin, biaya kanal, SKU, atau VIP...', fr: 'Question sur les marges, frais, SKU ou VIP...', es: 'Pregunte sobre márgenes, comisiones o stock...', de: 'Fragen zu Margen, Gebühren, SKUs oder VIPs...',
  },
  'copilot.querying': {
    en: 'Querying workspace ledger...', vi: 'Đang truy vấn sổ cái cửa hàng...', zh: '正在查询店铺实时账本...', ja: 'ワークスペース元帳を照会中...', ko: '워크스페이스 원장 조회 중...', th: 'กำลังประมวลผลข้อมูลร้านค้า...', id: 'Memeriksa buku besar toko...', fr: 'Analyse du grand livre...', es: 'Consultando libro mayor...', de: 'Hauptbuch wird abgefragt...',
  },

  // Settings
  'settings.title': {
    en: 'Settings & Preferences', vi: 'Cài đặt & Tuỳ chỉnh', zh: '设置与偏好', ja: '設定と環境設定', ko: '설정 및 환경설정', th: 'การตั้งค่าและค่ากำหนด', id: 'Pengaturan & Preferensi', fr: 'Paramètres et préférences', es: 'Configuración y preferencias', de: 'Einstellungen & Präferenzen',
  },
  'settings.subtitle': {
    en: 'Manage your personal profile, interface language, security, and workspace configuration.',
    vi: 'Quản lý thông tin tài khoản, ngôn ngữ hiển thị, mật khẩu bảo mật và cấu hình cửa hàng.',
    zh: '管理个人账户信息、多语言界面、登录密码与店铺全局参数。',
    ja: '個人プロフィール、表示言語、パスワード、ワークスペース設定を管理します。',
    ko: '개인 프로필, 다국어 인터페이스, 보안 비밀번호 및 스토어 설정을 관리합니다.',
    th: 'จัดการข้อมูลส่วนตัว ภาษาของระบบ รหัสผ่าน และการตั้งค่าร้านค้า',
    id: 'Kelola profil akun, bahasa antarmuka, kata sandi, dan pengaturan toko.',
    fr: 'Gérez votre profil, la langue d’interface, le mot de passe et la boutique.',
    es: 'Administre su perfil, idioma de interfaz, contraseña y tienda.',
    de: 'Verwalten Sie Profil, Sprache, Passwort und Shop-Konfiguration.',
  },
  'settings.tab.account': {
    en: 'My Account', vi: 'Tài khoản của tôi', zh: '我的账户', ja: 'マイアカウント', ko: '내 계정', th: 'บัญชีของฉัน', id: 'Akun Saya', fr: 'Mon compte', es: 'Mi cuenta', de: 'Mein Konto',
  },
  'settings.tab.preferences': {
    en: 'Language & Display', vi: 'Ngôn ngữ & Hiển thị', zh: '语言与显示', ja: '言語と表示', ko: '언어 및 표시', th: 'ภาษาและการแสดงผล', id: 'Bahasa & Tampilan', fr: 'Langue et affichage', es: 'Idioma y pantalla', de: 'Sprache & Anzeige',
  },
  'settings.tab.security': {
    en: 'Security & Password', vi: 'Bảo mật & Mật khẩu', zh: '安全与密码', ja: 'セキュリティ', ko: '보안 및 비밀번호', th: 'ความปลอดภัยและรหัสผ่าน', id: 'Keamanan & Sandi', fr: 'Sécurité et mot de passe', es: 'Seguridad y contraseña', de: 'Sicherheit & Passwort',
  },
  'settings.tab.workspace': {
    en: 'Store & Workspace', vi: 'Cửa hàng & Không gian', zh: '店铺与工作区', ja: 'ストア設定', ko: '스토어 및 워크스페이스', th: 'ร้านค้าและพื้นที่ทำงาน', id: 'Toko & Ruang Kerja', fr: 'Boutique et espace', es: 'Tienda y espacio', de: 'Shop & Arbeitsbereich',
  },
  'settings.tab.channels': {
    en: 'Channels & Alerts', vi: 'Kênh bán & Cảnh báo', zh: '销售渠道与警报', ja: 'チャネルと通知', ko: '판매 채널 및 알림', th: 'ช่องทางขายและการแจ้งเตือน', id: 'Kanal & Peringatan', fr: 'Canaux et alertes', es: 'Canales y alertas', de: 'Kanäle & Warnungen',
  },
  'settings.tab.integrations': {
    en: 'VietQR & Integrations', vi: 'VietQR & Tích hợp', zh: '支付码与外部集成', ja: '決済QR・外部連携', ko: '결제 QR 및 연동', th: 'การชำระเงินและการเชื่อมต่อ', id: 'VietQR & Integrasi', fr: 'Paiement et intégrations', es: 'Pagos e integraciones', de: 'Zahlung & Integrationen',
  },
};

export type TranslationKey = keyof typeof KEY_DICTIONARY;

export function translate(key: TranslationKey, lang?: AppLanguage): string {
  const activeLang = lang || getPreferences().language;
  const row = KEY_DICTIONARY[key];
  if (!row) return String(key);
  return row[activeLang] || row.en;
}

export function useI18n() {
  const [prefs, setPrefs] = useState<UserPreferences>(() => getPreferences());

  useEffect(() => {
    const handler = (e: Event) => {
      const custom = e as CustomEvent<UserPreferences>;
      setPrefs(custom.detail || getPreferences());
    };
    window.addEventListener(PREFS_EVENT, handler);
    return () => window.removeEventListener(PREFS_EVENT, handler);
  }, []);

  const updatePrefs = useCallback((patch: Partial<UserPreferences>) => {
    const next = updatePreferences(patch);
    setPrefs(next);
    return next;
  }, []);

  const setLang = useCallback(
    (language: AppLanguage) => {
      updatePrefs({ language });
    },
    [updatePrefs],
  );

  const t = useCallback(
    (key: TranslationKey) => {
      const row = KEY_DICTIONARY[key];
      if (!row) return String(key);
      return row[prefs.language] || row.en;
    },
    [prefs.language],
  );

  const tx = useCallback(
    (englishPhrase: string) => lookupPhrase(englishPhrase, prefs.language),
    [prefs.language],
  );

  const currentLanguageMeta =
    SUPPORTED_LANGUAGES.find((l) => l.code === prefs.language) || SUPPORTED_LANGUAGES[0];

  return {
    lang: prefs.language,
    currentLanguageMeta,
    languages: SUPPORTED_LANGUAGES,
    prefs,
    setLang,
    updatePrefs,
    t,
    tx,
  };
}
