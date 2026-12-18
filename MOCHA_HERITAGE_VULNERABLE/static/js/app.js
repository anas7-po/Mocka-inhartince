function showToast(msg, isError = false) {
  const el = document.getElementById("mochaToast");
  if (!el) return;
  el.textContent = msg;
  el.style.borderColor = isError ? "#e06c6c" : "#C59B4A";
  el.style.display = "block";
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => {
    el.style.display = "none";
  }, 3600);
}

async function apiRequest(url, method = "GET", body = null) {
  const opts = {
    method,
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
  };
  if (body !== null) {
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

async function switchCurrency(curr) {
  const { ok } = await apiRequest("/api/currency", "POST", { currency: curr });
  if (ok) {
    window.location.reload();
  }
}

async function quickAddToCart(productId, weightGrams = 250, quantity = 1) {
  const { ok, data } = await apiRequest("/api/cart/add", "POST", {
    product_id: productId,
    weight_grams: weightGrams,
    quantity: quantity,
  });
  if (ok) {
    showToast("تمت إضافة المحصول إلى سلة التسوق بنجاح");
    const badge = document.getElementById("cartCountBadge");
    if (badge && typeof data.cart_count !== "undefined") {
      badge.textContent = data.cart_count;
    }
  } else {
    showToast(data.error || "تعذرت الإضافة للسلة", true);
  }
}

async function toggleWishlist(productId) {
  const { ok, status, data } = await apiRequest("/api/wishlist/toggle", "POST", { product_id: productId });
  if (status === 401) {
    showToast("يرجى تسجيل الدخول لحفظ المحاصيل في المفضلة", true);
    return;
  }
  if (ok) {
    showToast(data.message || "تم تحديث المفضلة");
  } else {
    showToast(data.error || "حدث خطأ", true);
  }
}

function copyText(text) {
  navigator.clipboard?.writeText(text).then(() => showToast("تم النسخ: " + text));
}
