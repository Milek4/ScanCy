export function formatLivePlate(input) {
    input.value = (input.value || '').replace(/\s+/g, '').toUpperCase();
}

export function handleFileSelect(
    event,
    containerId,
    targetArray,
    {
        showToastFn = (...args) => showToast(...args),
        renderPreviewsFn = (...args) => renderPreviews(...args),
    } = {}
) {
    const selected = Array.from(event.target.files);

    const validImages = selected.filter(file => file.type.startsWith('image/'));
    if (validImages.length < selected.length) {
        showToastFn("Możesz dodawać wyłącznie pliki graficzne (zdjęcia)!", "error");
    }

    if (targetArray.length + validImages.length > 6) {
        showToastFn("Możesz wybrać maksymalnie 6 zdjęć!", "error");
        return;
    }

    validImages.forEach(file => targetArray.push(file));
    renderPreviewsFn(containerId, targetArray);
    event.target.value = '';
}

export function resizeImage(
    file,
    maxWidth = 1920,
    maxHeight = 1080,
    {
        ImageCtor = globalThis.Image,
        createObjectURLFn = (f) => URL.createObjectURL(f),
        revokeObjectURLFn = (u) => URL.revokeObjectURL(u),
        createCanvasFn = () => document.createElement('canvas'),
        FileCtor = globalThis.File,
    } = {}
) {
    return new Promise((resolve) => {
        const img = new ImageCtor();
        img.src = createObjectURLFn(file);
        img.onload = () => {
            let width = img.width;
            let height = img.height;

            if (width > maxWidth || height > maxHeight) {
                if (width / height > maxWidth / maxHeight) {
                    height = Math.round((height * maxWidth) / width);
                    width = maxWidth;
                } else {
                    width = Math.round((width * maxHeight) / height);
                    height = maxHeight;
                }
            }

            const canvas = createCanvasFn();
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, width, height);

            canvas.toBlob((blob) => {
                revokeObjectURLFn(img.src);
                resolve(new FileCtor([blob], `${Date.now()}_fhd.jpg`, { type: 'image/jpeg' }));
            }, 'image/jpeg', 0.85);
        };
    });
}

export async function uploadPhotos(
    filesArray,
    {
        dbClient = db,
        resizeImageFn = (file, w, h) => resizeImage(file, w, h),
        showToastFn = (...args) => showToast(...args),
    } = {}
) {
    const uploadedUrls = [];

    for (const file of filesArray) {
        const resizedFile = await resizeImageFn(file, 1920, 1080);
        const filePath = `vehicles/${Date.now()}_${Math.random().toString(36).substring(2, 7)}.jpg`;

        const { error: uploadError } = await dbClient.storage
            .from('pojazdy_zdjecia')
            .upload(filePath, resizedFile);

        if (uploadError) {
            console.error("Błąd wysyłania:", uploadError);
            showToastFn("Błąd przesyłania zdjęcia: " + uploadError.message, "error");
            continue;
        }

        const { data } = dbClient.storage.from('pojazdy_zdjecia').getPublicUrl(filePath);
        if (data?.publicUrl) {
            uploadedUrls.push(data.publicUrl);
        }
    }

    return uploadedUrls;
}

export async function wczytajRadiowozy({
    dbClient = db,
    bazaDataObj = window.bazaData,
    wypelnijTabeleFn = (id, d) => wypelnijTabele(id, d),
} = {}) {
    const { data } = await dbClient.from('radiowozy').select('*').order('created_at', { ascending: false });
    bazaDataObj['tabelaRadiowozy'] = data || [];
    wypelnijTabeleFn('tabelaRadiowozy', data);
}

export async function wczytajSkradzione({
    dbClient = db,
    bazaDataObj = window.bazaData,
    wypelnijTabeleFn = (id, d) => wypelnijTabele(id, d),
} = {}) {
    const { data } = await dbClient.from('skradzione').select('*').order('created_at', { ascending: false });
    bazaDataObj['tabelaSkradzione'] = data || [];
    wypelnijTabeleFn('tabelaSkradzione', data);
}

export function wypelnijTabele(elementId, dane, { doc = document } = {}) {
    const tbody = doc.querySelector(`#${elementId} tbody`);
    tbody.innerHTML = '';
    if (!dane) return;

    dane.forEach((auto, carIndex) => {
        let galeriaHtml = '-';
        if (auto.zdjecia && auto.zdjecia.length > 0) {
            galeriaHtml = '<div class="photo-gallery">';
            auto.zdjecia.forEach((url, imgIndex) => {
                galeriaHtml += `<img src="${url}" class="photo-thumb" onclick="openGalleryModal('${elementId}', ${carIndex}, ${imgIndex})" alt="Samochód">`;
            });
            galeriaHtml += '</div>';
        }

        tbody.innerHTML += `
            <tr>
                <td>${galeriaHtml}</td>
                <td>${auto.marka || ''}</td>
                <td>${auto.model || ''}</td>
                <td>${auto.rok || ''}</td>
                <td>${auto.kolor || ''}</td>
                <td><strong>${auto.rejestracja || ''}</strong></td>
                <td>${auto.opis || ''}</td>
            </tr>
        `;
    });
}