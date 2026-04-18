(function () {
  const form = document.getElementById("analyze-form");
  const input = document.getElementById("image-input");
  const previewWrap = document.getElementById("preview-wrap");
  const previewImg = document.getElementById("preview-img");
  const weightInput = document.getElementById("user-weight");
  const commentsInput = document.getElementById("user-comments");
  const spinner = document.getElementById("spinner");
  const errBox = document.getElementById("error-box");
  const resultSection = document.getElementById("result-section");
  const summary = document.getElementById("result-summary");
  const tbody = document.querySelector("#ingredients-table tbody");
  const assumptionsList = document.getElementById("assumptions-list");
  const warningsList = document.getElementById("warnings-list");
  const sourcesList = document.getElementById("sources-list");
  const detailWrap = document.getElementById("detail-link-wrap");
  const detailLink = document.getElementById("detail-link");
  const submitBtn = document.getElementById("submit-btn");

  if (!form || !input) {
    return;
  }

  input.addEventListener("change", function () {
    const file = input.files && input.files[0];
    if (!file) {
      previewWrap.classList.add("hidden");
      return;
    }
    const reader = new FileReader();
    reader.onload = function (e) {
      previewImg.src = e.target.result;
      previewWrap.classList.remove("hidden");
    };
    reader.readAsDataURL(file);
  });

  function setLoading(on) {
    spinner.classList.toggle("hidden", !on);
    submitBtn.disabled = on;
  }

  function showError(msg) {
    errBox.textContent = msg;
    errBox.classList.remove("hidden");
  }

  function clearError() {
    errBox.textContent = "";
    errBox.classList.add("hidden");
  }

  function escapeHtml(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  function isUserPortionWeight(data) {
    const src = data.weight_source;
    if (src === "user") {
      return true;
    }
    if (src && typeof src === "object" && src.value === "user") {
      return true;
    }
    const uo = data.user_weight_override_g;
    return uo !== null && uo !== undefined && uo !== "";
  }

  function weightCaption(data) {
    const finalG = Math.round(data.final_weight_g || 0);
    if (isUserPortionWeight(data)) {
      return (
        "Вес порции: <strong>" +
        finalG +
        " г</strong> (как вы указали)"
      );
    }
    return (
      "Вес порции (оценка по фото): <strong>" +
      finalG +
      " г</strong>"
    );
  }

  function renderList(ul, items, emptyText) {
    ul.innerHTML = "";
    if (!items || !items.length) {
      const li = document.createElement("li");
      li.className = "muted small";
      li.textContent =
        emptyText ||
        "Нет пунктов.";
      ul.appendChild(li);
      return;
    }
    items.forEach(function (t) {
      const li = document.createElement("li");
      li.textContent = t;
      ul.appendChild(li);
    });
  }

  function renderResult(data) {
    summary.innerHTML = "";
    const dish = document.createElement("div");
    dish.innerHTML =
      "<h2>" +
      (data.dish_name || "Блюдо") +
      "</h2>" +
      "<p class=\"muted\">Уверенность: " +
      Math.round((data.confidence || 0) * 100) +
      "% · " +
      weightCaption(data) +
      "</p>" +
      (data.user_comments
        ? "<p class=\"preserve-ws\"><strong>Комментарии:</strong> " +
          escapeHtml(data.user_comments) +
          "</p>"
        : "");
    summary.appendChild(dish);
    const prices = document.createElement("div");
    prices.innerHTML =
      "<p class=\"stat\">Ккал всего: <strong>" +
      Math.round(data.estimated_total_calories || 0) +
      "</strong></p>" +
      "<p class=\"stat\">ккал/100г: <strong>" +
      (data.calories_per_100g || 0).toFixed(1) +
      "</strong></p>" +
      "<p class=\"stat\">Готовое блюдо: <strong>" +
      Math.round(data.estimated_ready_meal_price_rub || 0) +
      " ₽</strong></p>" +
      "<p class=\"stat\">Дома: <strong>" +
      Math.round(data.estimated_home_cooking_cost_rub || 0) +
      " ₽</strong></p>";
    summary.appendChild(prices);

    tbody.innerHTML = "";
    (data.ingredients || []).forEach(function (ing) {
      const tr = document.createElement("tr");
      tr.innerHTML =
        "<td>" +
        ing.name +
        "</td><td>" +
        (ing.weight_g || 0).toFixed(1) +
        "</td><td>" +
        Math.round(ing.kcal_per_100g || 0) +
        "</td><td>" +
        Math.round(ing.estimated_calories || 0) +
        "</td><td>" +
        Math.round(ing.home_cost_rub || 0) +
        "</td>";
      tbody.appendChild(tr);
    });

    renderList(
      assumptionsList,
      data.assumptions,
      "Обычно здесь допущения модели (порция, невидимые ингредиенты). " +
        "Список пуст — см. сводку выше."
    );
    renderList(
      warningsList,
      data.warnings,
      "Предупреждений нет: низкая уверенность и спорные моменты " +
        "модель не отметила."
    );

    sourcesList.innerHTML = "";
    (data.search_sources || []).forEach(function (s) {
      const li = document.createElement("li");
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = s.kind || "";
      li.appendChild(badge);
      if (s.url) {
        const a = document.createElement("a");
        a.href = s.url;
        a.target = "_blank";
        a.rel = "noopener";
        a.textContent = s.title || s.url;
        li.appendChild(a);
      } else {
        li.appendChild(
          document.createTextNode(s.title || "")
        );
      }
      const q = document.createElement("div");
      q.className = "muted small";
      q.textContent = s.query || "";
      li.appendChild(q);
      sourcesList.appendChild(li);
    });

    if (data.analysis_id) {
      detailLink.href = "/analysis/" + data.analysis_id;
      detailWrap.classList.remove("hidden");
    } else {
      detailWrap.classList.add("hidden");
    }

    resultSection.classList.remove("hidden");
  }

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    clearError();
    const file = input.files && input.files[0];
    if (!file) {
      showError("Выберите изображение.");
      return;
    }
    const fd = new FormData();
    fd.append("image", file);
    const w = (weightInput.value || "").trim();
    if (w) {
      fd.append("user_weight_grams", w);
    }
    if (commentsInput) {
      const c = (commentsInput.value || "").trim();
      if (c) {
        fd.append("user_comments", c);
      }
    }
    setLoading(true);
    fetch("/api/v1/analyze", {
      method: "POST",
      body: fd,
    })
      .then(function (res) {
        return res.json().then(function (body) {
          if (!res.ok) {
            const msg =
              body && body.detail
                ? JSON.stringify(body.detail)
                : "Ошибка сервера";
            throw new Error(msg);
          }
          return body;
        });
      })
      .then(renderResult)
      .catch(function (e) {
        showError(e.message || "Не удалось выполнить анализ.");
      })
      .finally(function () {
        setLoading(false);
      });
  });
})();
