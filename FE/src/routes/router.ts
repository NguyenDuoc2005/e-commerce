import { ROUTES_CONSTANTS } from "@/constants/path";
import { ROLES } from "@/constants/roles";
import { createRouter, createWebHistory } from "vue-router";
import type { RouteMeta, RouteRecordRaw } from "vue-router";
import {
  ACCESS_TOKEN_STORAGE_KEY,
  REFRESH_TOKEN_STORAGE_KEY,
  USER_INFO_STORAGE_KEY,
} from '@/constants/storageKey'
import { localStorageAction } from '@/utils/storage'
import type { UserInformation } from '@/types/auth.type'
import { getExpireTime, getUserInformation } from '@/utils/token.helper'
import { chatbotDemoEnabled, chatbotEnabled } from '@/services/chatbot/flags'

const BUYER_ROUTE_META = { requiresRole: ROLES.USERS, requiresAuth: true } satisfies RouteMeta
const SELLER_ROUTE_META = { requiresRole: ROLES.SELLER, requiresAuth: true } satisfies RouteMeta
const ADMIN_ROUTE_META = { requiresRole: ROLES.ADMIN, requiresAuth: true } satisfies RouteMeta

export const routes: RouteRecordRaw[] = [
  ...(chatbotDemoEnabled ? [{
    path: '/chatbot-demo',
    name: 'chatbot-demo',
    component: () => import('@/pages/users/chatbot/BuyerAssistant.vue'),
    props: { demo: true }
  }] : []),
  {
    path: ROUTES_CONSTANTS.REDIRECT.path,
    name: ROUTES_CONSTANTS.REDIRECT.name,
    component: () => import('@/routes/guard/Redirect.vue')
  },
  {
    path: ROUTES_CONSTANTS.USERS.path,
    redirect: `${ROUTES_CONSTANTS.USERS.path}/${ROUTES_CONSTANTS.USERS.children.TRANGCHU.path}`,
    component: () => import("@/layout/Users.vue"),
    children: [
      ...(chatbotEnabled ? [{
        path: 'tro-ly-mua-sam',
        name: 'buyer-assistant',
        component: () => import('@/pages/users/chatbot/BuyerAssistant.vue'),
        meta: BUYER_ROUTE_META
      }] : []),
      {
        path: ROUTES_CONSTANTS.USERS.children.TRANGCHU.path,
        name: ROUTES_CONSTANTS.USERS.children.TRANGCHU.name,
        component: () => import("@/pages/users/home/HomeView.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.LOGIN.path,
        name: ROUTES_CONSTANTS.USERS.children.LOGIN.name,
        component: () => import("@/pages/auth/LoginPage.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.REGISTER.path,
        name: ROUTES_CONSTANTS.USERS.children.REGISTER.name,

        component: () => import("@/pages/auth/RegisterPage.vue"),

      },
      {
        path: ROUTES_CONSTANTS.USERS.children.DANG_KY_BAN_HANG.path,
        name: ROUTES_CONSTANTS.USERS.children.DANG_KY_BAN_HANG.name,
        component: () => import("@/pages/users/seller/SellerRegistration.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.DONMUA.path,
        name: ROUTES_CONSTANTS.USERS.children.DONMUA.name,

        component: () => import("@/pages/users/orderhistory/OrderHistory.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.DONMUA_DETAIL.path,
        name: ROUTES_CONSTANTS.USERS.children.DONMUA_DETAIL.name,

        component: () => import("@/pages/users/orderhistory/OrderDetail.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.DISPUTES.path,
        name: ROUTES_CONSTANTS.USERS.children.DISPUTES.name,
        component: () => import("@/pages/users/disputes/BuyerDisputes.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.CHAT.path,
        name: ROUTES_CONSTANTS.USERS.children.CHAT.name,
        component: () => import("@/pages/users/chat/BuyerChat.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.FLASH_SALE.path,
        name: ROUTES_CONSTANTS.USERS.children.FLASH_SALE.name,
        component: () => import("@/pages/users/flash-sale/FlashSalePage.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.LIENHE.path,
        name: ROUTES_CONSTANTS.USERS.children.LIENHE.name,

        component: () => import("@/pages/users/home/ContactPage.vue"),

      },
      {
        path: ROUTES_CONSTANTS.USERS.children.GIOITHIEU.path,
        name: ROUTES_CONSTANTS.USERS.children.GIOITHIEU.name,

        component: () => import("@/pages/users/home/GioiThieu.vue"),

      },
      {
        path: ROUTES_CONSTANTS.USERS.children.TRACUU.path,
        name: ROUTES_CONSTANTS.USERS.children.TRACUU.name,

        component: () => import("@/pages/users/home/TraCuu.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.SANPHAM.path,
        name: ROUTES_CONSTANTS.USERS.children.SANPHAM.name,
        component: () => import("@/pages/users/products/ProductsView.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.SANPHAMCHITIET.path,
        name: ROUTES_CONSTANTS.USERS.children.SANPHAMCHITIET.name,
        component: () => import("@/pages/users/products/ProductDetail.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.SHOP_DETAIL.path,
        name: ROUTES_CONSTANTS.USERS.children.SHOP_DETAIL.name,
        component: () => import("@/pages/users/seller/ShopDetail.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.THANHTOAN.path,
        name: ROUTES_CONSTANTS.USERS.children.THANHTOAN.name,
        component: () => import("@/pages/users/checkout/CheckoutView.vue"),
        meta: BUYER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.THANHTOANTHANHCONG.path,
        name: ROUTES_CONSTANTS.USERS.children.THANHTOANTHANHCONG.name,
        component: () => import("@/pages/users/checkout/CheckoutSuccess.vue"),
      },
      {
        path: ROUTES_CONSTANTS.USERS.children.GIOHANG.path,
        name: ROUTES_CONSTANTS.USERS.children.GIOHANG.name,
        component: () => import("@/pages/users/cart/CartView.vue"),
      },


      {
        path: ROUTES_CONSTANTS.USERS.children.THONGTINCANHAN.path,
        name: ROUTES_CONSTANTS.USERS.children.THONGTINCANHAN.name,
        component: () => import('@/pages/users/profile/ProfileView.vue'),
        meta: BUYER_ROUTE_META,
      },

    ]

  },
  // Not Found route
  {
    path: ROUTES_CONSTANTS.NOT_FOUND.path,
    name: ROUTES_CONSTANTS.NOT_FOUND.name,
    component: () => import("@/pages/404/NotFound.vue"),
  },
  // 403 route
  {
    path: ROUTES_CONSTANTS.FORBIDDEN.path,
    name: ROUTES_CONSTANTS.FORBIDDEN.name,
    component: () => import("@/pages/403/Forbidden.vue"),
  },
  // 401 route
  {
    path: ROUTES_CONSTANTS.UNAUTHORIZED.path,
    name: ROUTES_CONSTANTS.UNAUTHORIZED.name,
    component: () => import("@/pages/401/Unauthorized.vue"),
  },

  {
    path: ROUTES_CONSTANTS.LOGIN.path,
    name: ROUTES_CONSTANTS.LOGIN.name,
    component: () => import('@/pages/auth/LoginAdmin.vue'),

  },

  {
    path: ROUTES_CONSTANTS.SELLER.path,
    redirect: `${ROUTES_CONSTANTS.SELLER.path}/${ROUTES_CONSTANTS.SELLER.children.DASHBOARD.path}`,
    component: () => import("@/layout/SellerCenterLayout.vue"),
    meta: SELLER_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.SELLER.children.DASHBOARD.path,
        name: ROUTES_CONSTANTS.SELLER.children.DASHBOARD.name,
        component: () => import("@/pages/seller/dashboard/SellerDashboard.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.ORDERS.path,
        name: ROUTES_CONSTANTS.SELLER.children.ORDERS.name,
        component: () => import("@/pages/seller/orders/SellerOrders.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.PRODUCTS.path,
        name: ROUTES_CONSTANTS.SELLER.children.PRODUCTS.name,
        component: () => import("@/pages/seller/products/SellerProducts.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.VOUCHERS.path,
        name: ROUTES_CONSTANTS.SELLER.children.VOUCHERS.name,
        component: () => import("@/pages/seller/vouchers/SellerVouchers.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.FLASH_SALES.path,
        name: ROUTES_CONSTANTS.SELLER.children.FLASH_SALES.name,
        component: () => import("@/pages/seller/flash-sale/SellerFlashSales.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.PAYOUT.path,
        name: ROUTES_CONSTANTS.SELLER.children.PAYOUT.name,
        component: () => import("@/pages/seller/payout/SellerPayout.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.REVIEWS.path,
        name: ROUTES_CONSTANTS.SELLER.children.REVIEWS.name,
        component: () => import("@/pages/seller/reviews/SellerReviews.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.PROFILE.path,
        name: ROUTES_CONSTANTS.SELLER.children.PROFILE.name,
        component: () => import("@/pages/seller/profile/SellerProfile.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.DISPUTES.path,
        name: ROUTES_CONSTANTS.SELLER.children.DISPUTES.name,
        component: () => import("@/pages/seller/disputes/SellerDisputes.vue"),
        meta: SELLER_ROUTE_META,
      },
      {
        path: ROUTES_CONSTANTS.SELLER.children.CHAT.path,
        name: ROUTES_CONSTANTS.SELLER.children.CHAT.name,
        component: () => import("@/pages/seller/chat/SellerChat.vue"),
        meta: SELLER_ROUTE_META,
      },
    ],
  },

  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.THONG_KE.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.THONG_KE.path,
        name: ROUTES_CONSTANTS.ADMIN.children.THONG_KE.name,
        component: () => import("@/pages/admin/thongke/MarketplaceStatistics.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true }
      },
      {
        path: ROUTES_CONSTANTS.ADMIN.children.FLASH_SALES.path,
        name: ROUTES_CONSTANTS.ADMIN.children.FLASH_SALES.name,
        component: () => import("@/pages/admin/flash-sale/AdminFlashSales.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true }
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.CAMPAIGNS.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGNS.path,
        name: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGNS.name,
        component: () => import("@/pages/admin/campaign/Campaigns.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true }
      },
    ],
  },

  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_CREATE.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_CREATE.path,
        name: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_CREATE.name,
        component: () => import("@/pages/admin/campaign/CampaignCreate.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true }
      },
    ],
  },

  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_EDIT.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_EDIT.path,
        name: ROUTES_CONSTANTS.ADMIN.children.CAMPAIGN_EDIT.name,
        component: () => import("@/pages/admin/campaign/CampaignEdit.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true }
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.KHACH_HANG.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.KHACH_HANG.path,
        name: ROUTES_CONSTANTS.ADMIN.children.KHACH_HANG.name,
        component: () => import("@/pages/admin/khachhang/KhachHang.vue"),
        meta: ADMIN_ROUTE_META,
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.NHAN_VIEN.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.NHAN_VIEN.path,
        name: ROUTES_CONSTANTS.ADMIN.children.NHAN_VIEN.name,
        component: () => import("@/pages/admin/nhanvien/NhanVien.vue"),
        meta: ADMIN_ROUTE_META,
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.THEM_NHAN_VIEN.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.THEM_NHAN_VIEN.path,
        name: ROUTES_CONSTANTS.ADMIN.children.THEM_NHAN_VIEN.name,
        component: () => import("@/pages/admin/nhanvien/NhanVienModal.vue"),
        meta: ADMIN_ROUTE_META,
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.THEM_KHACH_HANG.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.THEM_KHACH_HANG.path,
        name: ROUTES_CONSTANTS.ADMIN.children.THEM_KHACH_HANG.name,
        component: () => import("@/pages/admin/khachhang/KhachHangModal.vue"),
        meta: ADMIN_ROUTE_META,
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.VOUCHER.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.VOUCHER.path,
        name: ROUTES_CONSTANTS.ADMIN.children.VOUCHER.name,
        component: () => import("@/pages/admin/voucher/Voucher.vue"),
        meta: ADMIN_ROUTE_META,
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    redirect: `${ROUTES_CONSTANTS.ADMIN.path}/${ROUTES_CONSTANTS.ADMIN.children.SELLER_APPROVAL.path}`,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.SELLER_APPROVAL.path,
        name: ROUTES_CONSTANTS.ADMIN.children.SELLER_APPROVAL.name,
        component: () => import("@/pages/admin/seller/SellerApproval.vue"),
        meta: {
          requiresRole: ROLES.ADMIN,
          requiresAuth: true,
        },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.BANNERS.path,
        name: ROUTES_CONSTANTS.ADMIN.children.BANNERS.name,
        component: () => import("@/pages/admin/banner/PlatformBanners.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.PAYOUT.path,
        name: ROUTES_CONSTANTS.ADMIN.children.PAYOUT.name,
        component: () => import("@/pages/admin/payout/AdminPayout.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.REPORTS.path,
        name: ROUTES_CONSTANTS.ADMIN.children.REPORTS.name,
        component: () => import("@/pages/admin/reports/AdminReports.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.DISPUTES.path,
        name: ROUTES_CONSTANTS.ADMIN.children.DISPUTES.name,
        component: () => import("@/pages/admin/disputes/AdminDisputes.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.CATEGORIES.path,
        name: ROUTES_CONSTANTS.ADMIN.children.CATEGORIES.name,
        component: () => import("@/pages/admin/category/CategoryManagement.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
  {
    path: ROUTES_CONSTANTS.ADMIN.path,
    component: () => import("@/layout/PlatformAdminLayout.vue"),
    meta: ADMIN_ROUTE_META,
    children: [
      {
        path: ROUTES_CONSTANTS.ADMIN.children.PRODUCT_ATTRIBUTES.path,
        name: ROUTES_CONSTANTS.ADMIN.children.PRODUCT_ATTRIBUTES.name,
        component: () => import("@/pages/admin/product-attributes/ProductAttributes.vue"),
        meta: { requiresRole: ROLES.ADMIN, requiresAuth: true },
      },
    ],
  },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

const clearStoredAuth = () => {
  localStorageAction.remove(USER_INFO_STORAGE_KEY)
  localStorageAction.remove(ACCESS_TOKEN_STORAGE_KEY)
  localStorageAction.remove(REFRESH_TOKEN_STORAGE_KEY)
}

const readStoredAccessToken = (): string | null => {
  try {
    return localStorageAction.get(ACCESS_TOKEN_STORAGE_KEY) as string | null
  } catch {
    clearStoredAuth()
    return null
  }
}

const getActiveUser = (accessToken: string | null): UserInformation | null => {
  if (!accessToken) return null
  try {
    const expiresAt = getExpireTime(accessToken) * 1000
    if (!Number.isFinite(expiresAt) || expiresAt <= Date.now()) return null
    return getUserInformation(accessToken)
  } catch {
    return null
  }
}

router.beforeEach((to) => {
  const requiredRole = to.meta.requiresRole as string | undefined
  const requiresAuth = Boolean(to.meta.requiresAuth || requiredRole)
  if (!requiresAuth) return true

  const user = getActiveUser(readStoredAccessToken())
  if (!user) {
    clearStoredAuth()
    const loginRoute = requiredRole === ROLES.ADMIN
      ? ROUTES_CONSTANTS.LOGIN.name
      : ROUTES_CONSTANTS.USERS.children.LOGIN.name
    return { name: loginRoute, query: { redirect: to.fullPath } }
  }

  localStorageAction.set(USER_INFO_STORAGE_KEY, user)
  const roles = user.roles?.length ? user.roles : user.role ? [user.role] : []
  if (requiredRole && !roles.includes(requiredRole)) {
    return { name: ROUTES_CONSTANTS.FORBIDDEN.name }
  }
  return true
})
