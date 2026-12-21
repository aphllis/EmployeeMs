(() => {
    const widget = document.getElementById("notification-widget");
    if (!widget) {
        return;
    }

    const badge = document.getElementById("notification-unread-count");
    const itemsContainer = document.getElementById("notification-dropdown-items");
    const toastContainer = document.getElementById("notification-toast-container");
    const csrfToken = widget.querySelector(
        'input[name="csrfmiddlewaretoken"]'
    )?.value;

    let lastNotificationId = 0;
    let initialized = false;
    let isLoading = false;

    function updateUnreadCount(count) {
        const unreadCount = Number(count) || 0;
        badge.textContent = unreadCount > 99 ? "99+" : String(unreadCount);
        badge.classList.toggle("d-none", unreadCount === 0);
        badge.setAttribute("aria-label", `${unreadCount} 条未读通知`);

        const markAllButton = widget.querySelector(
            "[data-notification-mark-all]"
        );
        markAllButton.disabled = unreadCount === 0;
    }

    function createNotificationLink(item) {
        const link = document.createElement("a");
        link.className = `dropdown-item notification-dropdown-item${
            item.is_read ? "" : " is-unread"
        }`;
        link.href = item.target_url || widget.dataset.centerUrl;
        link.dataset.notificationOpen = "";
        link.dataset.notificationId = String(item.id);
        link.dataset.readUrl = item.read_url;
        link.dataset.isRead = String(item.is_read);

        const title = document.createElement("span");
        title.className = "notification-dropdown-item-title fw-semibold";
        title.textContent = item.title;

        const meta = document.createElement("span");
        meta.className = "small text-muted";
        meta.textContent = `${item.category} · ${item.created_at}`;

        link.append(title, meta);
        if (item.body) {
            const body = document.createElement("span");
            body.className = "d-block small text-muted mt-1";
            body.textContent = item.body;
            link.append(body);
        }
        return link;
    }

    function renderDropdownItems(items) {
        itemsContainer.replaceChildren();
        if (!items.length) {
            const emptyMessage = document.createElement("div");
            emptyMessage.className = "px-3 py-4 text-center small text-muted";
            emptyMessage.textContent = "暂无通知";
            itemsContainer.append(emptyMessage);
            return;
        }

        const fragment = document.createDocumentFragment();
        items.forEach((item) => fragment.append(createNotificationLink(item)));
        itemsContainer.append(fragment);
    }

    async function postJson(url) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Accept": "application/json",
                "X-Requested-With": "XMLHttpRequest",
                "X-CSRFToken": csrfToken,
            },
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok || !result.success) {
            throw new Error(result.error || "通知状态更新失败");
        }
        return result;
    }

    function showToast(item) {
        if (!toastContainer || !window.bootstrap?.Toast) {
            return;
        }

        const toast = document.createElement("div");
        toast.className = "toast shadow-sm";
        toast.setAttribute("role", "status");
        toast.setAttribute("aria-live", "polite");
        toast.setAttribute("aria-atomic", "true");

        const header = document.createElement("div");
        header.className = "toast-header";
        const heading = document.createElement("strong");
        heading.className = "me-auto";
        heading.textContent = item.category;
        const timestamp = document.createElement("small");
        timestamp.textContent = item.created_at;
        const closeButton = document.createElement("button");
        closeButton.type = "button";
        closeButton.className = "btn-close";
        closeButton.setAttribute("data-bs-dismiss", "toast");
        closeButton.setAttribute("aria-label", "关闭");
        header.append(heading, timestamp, closeButton);

        const body = document.createElement("div");
        body.className = "toast-body";
        const title = document.createElement("div");
        title.className = "fw-semibold";
        title.textContent = item.title;
        body.append(title);
        if (item.body) {
            const description = document.createElement("div");
            description.className = "small mt-1";
            description.textContent = item.body;
            body.append(description);
        }

        const link = document.createElement("a");
        link.className = "notification-toast-link";
        link.href = item.target_url || widget.dataset.centerUrl;
        link.textContent = "查看通知";
        link.dataset.notificationOpen = "";
        link.dataset.notificationId = String(item.id);
        link.dataset.readUrl = item.read_url;
        link.dataset.isRead = String(item.is_read);
        body.append(link);

        toast.append(header, body);
        toastContainer.append(toast);
        toast.addEventListener("hidden.bs.toast", () => toast.remove());
        window.bootstrap.Toast.getOrCreateInstance(toast, { delay: 7000 }).show();
    }

    async function refreshNotifications() {
        if (isLoading) {
            return;
        }
        isLoading = true;

        try {
            const url = new URL(widget.dataset.feedUrl, window.location.href);
            if (initialized) {
                url.searchParams.set("after_id", String(lastNotificationId));
            }

            const response = await fetch(url, {
                credentials: "same-origin",
                headers: { "Accept": "application/json" },
            });
            const result = await response.json().catch(() => ({}));
            if (!response.ok || !result.success) {
                return;
            }

            updateUnreadCount(result.unread_count);
            renderDropdownItems(result.items || []);

            // 首次加载只展示历史，不弹一串旧消息；轮询发现的新未读项才弹 Toast。
            if (initialized && document.visibilityState === "visible") {
                (result.new_items || [])
                    .filter((item) => !item.is_read)
                    .slice(-3)
                    .forEach(showToast);
            }
            lastNotificationId = Number(
                result.next_after_id ?? result.latest_id ?? lastNotificationId
            );
            initialized = true;
        } catch {
            // 临时网络错误不打断页面操作，下次轮询会继续尝试。
        } finally {
            isLoading = false;
        }
    }

    widget.addEventListener("click", async (event) => {
        const markAllButton = event.target.closest(
            "[data-notification-mark-all]"
        );
        if (!markAllButton) {
            return;
        }
        event.preventDefault();
        if (markAllButton.disabled) {
            return;
        }

        markAllButton.disabled = true;
        try {
            const result = await postJson(widget.dataset.markAllUrl);
            updateUnreadCount(result.unread_count);
            await refreshNotifications();
        } catch {
            markAllButton.disabled = false;
        }
    });

    // 通知中心和 Toast 都不在导航铃铛节点内，因此用文档级委托统一处理跳转。
    document.addEventListener("click", async (event) => {
        const link = event.target.closest("[data-notification-open]");
        if (!link || link.dataset.isRead === "true") {
            return;
        }

        event.preventDefault();
        const destination = link.href;
        try {
            const result = await postJson(link.dataset.readUrl);
            updateUnreadCount(result.unread_count);
        } catch {
            // 即使标记已读请求失败，也允许用户打开通知关联页面。
        }
        window.location.assign(destination);
    });

    refreshNotifications();
    window.setInterval(() => {
        if (document.visibilityState === "visible") {
            refreshNotifications();
        }
    }, 30000);
})();
