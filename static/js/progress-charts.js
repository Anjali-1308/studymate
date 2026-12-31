// Draws the charts of the progress page and the admin dashboard. Without Chart.js the tables still show every number.
(() => {
  const source = document.getElementById("chart-data");
  if (!source) return;
  if (!window.Chart) {
    document.querySelectorAll(".chart-box").forEach((box) => {
      box.hidden = true;
      box.parentElement.querySelector("details").open = true;
    });
    return;
  }

  const data = JSON.parse(source.textContent);
  const style = getComputedStyle(document.documentElement);
  const color = style.getPropertyValue("--bs-primary").trim() || "#0d6efd";
  const surface = style.getPropertyValue("--bs-body-bg").trim() || "#ffffff";
  const muted = style.getPropertyValue("--bs-secondary").trim() || "#6c757d";
  const grid = style.getPropertyValue("--bs-border-color").trim() || "#dee2e6";

  const options = (titles, max) => ({
    animation: false,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: { displayColors: false, callbacks: { title: (items) => titles[items[0].dataIndex] } },
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: muted } },
      y: {
        beginAtZero: true,
        max,
        border: { display: false },
        grid: { color: grid },
        ticks: { color: muted, precision: 0, maxTicksLimit: 6 },
      },
    },
  });

  const draw = (id, type, chart, dataset, max) => {
    const canvas = document.getElementById(id);
    if (!canvas || !chart?.values.length) return;
    new window.Chart(canvas, {
      type,
      data: {
        labels: chart.labels,
        datasets: [{ label: chart.name, data: chart.values, ...dataset }],
      },
      options: options(chart.titles, max),
    });
  };

  draw("week-chart", "bar", data.week, {
    backgroundColor: color,
    borderRadius: 4,
    maxBarThickness: 24,
  });
  draw(
    "quiz-chart",
    "line",
    data.quizzes,
    {
      backgroundColor: color,
      borderColor: color,
      borderWidth: 2,
      pointBorderColor: surface,
      pointBorderWidth: 2,
      pointHitRadius: 16,
      pointRadius: 6,
    },
    100,
  );
})();
