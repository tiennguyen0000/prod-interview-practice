function toQueryString(query = {}) {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      params.append(key, String(value));
    }
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export async function restRequest({
  baseUrl,
  path,
  method = "GET",
  query,
  body,
  formData,
  headers = {},
}) {
  const finalUrl = `${baseUrl}${path}${toQueryString(query)}`;
  const finalHeaders = { ...headers };

  const options = {
    method,
    headers: finalHeaders,
  };

  if (formData) {
    options.body = formData;
  } else if (body !== undefined) {
    finalHeaders["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const response = await fetch(finalUrl, options);
  const rawText = await response.text();

  let data;
  try {
    data = rawText ? JSON.parse(rawText) : {};
  } catch {
    data = { raw: rawText };
  }

  if (!response.ok) {
    const detail = data?.detail || data?.message || JSON.stringify(data);
    throw new Error(detail || `Request failed with status ${response.status}`);
  }

  return data;
}
