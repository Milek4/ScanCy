import { describe, it, expect, vi } from 'vitest';
import {
  formatLivePlate,
  handleFileSelect,
  resizeImage,
  uploadPhotos,
  wczytajRadiowozy,
  wczytajSkradzione,
  wypelnijTabele,
} from './IndexLogic.js';

describe('formatLivePlate', () => {
  it('usuwa spacje i zamienia litery na wielkie', () => {
    const input = { value: ' kr 8aa 15 ' };
    formatLivePlate(input);
    expect(input.value).toBe('KR8AA15');
  });

  it('bezpiecznie obsługuje pustą wartość', () => {
    const input = { value: '' };
    formatLivePlate(input);
    expect(input.value).toBe('');
  });
});

describe('handleFileSelect', () => {
  it('odrzuca pliki niebędące obrazami, wywołuje showToast i renderuje podgląd', () => {
    const showToastFn = vi.fn();
    const renderPreviewsFn = vi.fn();
    const targetArray = [];
    const event = {
      target: {
        files: [{ type: 'image/jpeg' }, { type: 'application/pdf' }],
        value: 'C:\\fakepath\\plik.jpg',
      },
    };

    handleFileSelect(event, 'preview-radiowoz', targetArray, {
      showToastFn,
      renderPreviewsFn,
    });

    expect(targetArray).toHaveLength(1);
    expect(showToastFn).toHaveBeenCalledWith(
      'Możesz dodawać wyłącznie pliki graficzne (zdjęcia)!',
      'error'
    );
    expect(renderPreviewsFn).toHaveBeenCalledWith('preview-radiowoz', targetArray);
    expect(event.target.value).toBe('');
  });

  it('blokuje dodanie, gdy przekroczony jest limit 6 zdjęć', () => {
    const showToastFn = vi.fn();
    const renderPreviewsFn = vi.fn();
    const targetArray = [{ type: 'image/png' }, { type: 'image/png' }, { type: 'image/png' }, { type: 'image/png' }, { type: 'image/png' }];
    const event = {
      target: {
        files: [{ type: 'image/jpeg' }, { type: 'image/webp' }],
        value: 'C:\\fakepath\\x.jpg',
      },
    };

    handleFileSelect(event, 'preview-skradzione', targetArray, {
      showToastFn,
      renderPreviewsFn,
    });

    expect(targetArray).toHaveLength(5);
    expect(showToastFn).toHaveBeenCalledWith('Możesz wybrać maksymalnie 6 zdjęć!', 'error');
    expect(renderPreviewsFn).not.toHaveBeenCalled();
  });
});

describe('resizeImage', () => {
  it('skaluje obraz większy niż 1920x1080 z zachowaniem proporcji i zwraca plik JPEG', async () => {
    const fakeBlob = new Blob(['img'], { type: 'image/jpeg' });
    const ctxMock = { drawImage: vi.fn() };
    const canvasMock = {
      width: 0,
      height: 0,
      getContext: vi.fn(() => ctxMock),
      toBlob: vi.fn((cb) => cb(fakeBlob)),
    };

    class FakeImage {
  constructor() {
    this.width = 3840;
    this.height = 2160;
    this.onload = null;
    this._src = '';
    this._loaded = false;
  }
  get src() {
    return this._src;
  }
  set src(val) {
    this._src = val;
    if (!val || this._loaded) return;
    this._loaded = true;
    queueMicrotask(() => {
      if (this.onload) this.onload();
    });
  }
}

    const createObjectURLFn = vi.fn(() => 'blob:mock-url');
    const revokeObjectURLFn = vi.fn();
    const createCanvasFn = vi.fn(() => canvasMock);

    const result = await resizeImage(
      { name: 'duze.png', type: 'image/png' },
      1920,
      1080,
      {
        ImageCtor: FakeImage,
        createObjectURLFn,
        revokeObjectURLFn,
        createCanvasFn,
      }
    );

    expect(canvasMock.width).toBe(1920);
    expect(canvasMock.height).toBe(1080);
    expect(ctxMock.drawImage).toHaveBeenCalledTimes(1);
    expect(revokeObjectURLFn).toHaveBeenCalledWith('blob:mock-url');
    expect(result).toBeInstanceOf(File);
    expect(result.type).toBe('image/jpeg');
    expect(result.name).toMatch(/_fhd\.jpg$/);
  });
});

describe('uploadPhotos', () => {
  it('wysyła przeskalowane zdjęcia i zwraca listę publicznych URL-i', async () => {
    const resizedMock = { name: '1_fhd.jpg', type: 'image/jpeg' };
    const resizeImageFn = vi.fn().mockResolvedValue(resizedMock);
    const showToastFn = vi.fn();

    const uploadMock = vi.fn().mockResolvedValue({ error: null });
    const getPublicUrlMock = vi.fn((path) => ({
      data: { publicUrl: `https://example.com/${path}` },
    }));

    const dbClient = {
      storage: {
        from: vi.fn(() => ({
          upload: uploadMock,
          getPublicUrl: getPublicUrlMock,
        })),
      },
    };

    const urls = await uploadPhotos([{ type: 'image/jpeg' }], {
      dbClient,
      resizeImageFn,
      showToastFn,
    });

    expect(resizeImageFn).toHaveBeenCalledWith({ type: 'image/jpeg' }, 1920, 1080);
    expect(uploadMock).toHaveBeenCalledTimes(1);
    expect(urls).toHaveLength(1);
    expect(urls[0]).toMatch(/^https:\/\/example\.com\/vehicles\/\d+_[a-z0-9]+\.jpg$/);
    expect(showToastFn).not.toHaveBeenCalled();
  });

  it('pokazuje błąd i pomija plik, gdy upload zwróci błąd', async () => {
    const resizeImageFn = vi.fn().mockResolvedValue({});
    const showToastFn = vi.fn();
    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    const dbClient = {
      storage: {
        from: vi.fn(() => ({
          upload: vi.fn().mockResolvedValue({ error: { message: 'Bucket error' } }),
          getPublicUrl: vi.fn(),
        })),
      },
    };

    const urls = await uploadPhotos([{ type: 'image/jpeg' }], {
      dbClient,
      resizeImageFn,
      showToastFn,
    });

    expect(urls).toEqual([]);
    expect(showToastFn).toHaveBeenCalledWith(
      'Błąd przesyłania zdjęcia: Bucket error',
      'error'
    );
    consoleErrorSpy.mockRestore();
  });
});

describe('wczytajRadiowozy i wczytajSkradzione', () => {
  it('wczytuje dane z tabeli radiowozy, zapisuje w bazaData i wywołuje wypelnijTabele', async () => {
    const rows = [{ id: 1, marka: 'BMW', model: 'Seria 3 GT', rejestracja: 'KR8AA15' }];
    const orderMock = vi.fn().mockResolvedValue({ data: rows });
    const dbClient = {
      from: vi.fn(() => ({
        select: vi.fn(() => ({
          order: orderMock,
        })),
      })),
    };
    const bazaDataObj = {};
    const wypelnijTabeleFn = vi.fn();

    await wczytajRadiowozy({ dbClient, bazaDataObj, wypelnijTabeleFn });

    expect(dbClient.from).toHaveBeenCalledWith('radiowozy');
    expect(bazaDataObj.tabelaRadiowozy).toEqual(rows);
    expect(wypelnijTabeleFn).toHaveBeenCalledWith('tabelaRadiowozy', rows);
  });

  it('wczytuje dane z tabeli skradzione, zapisuje w bazaData i wywołuje wypelnijTabele', async () => {
    const rows = [{ id: 2, marka: 'Honda', model: 'Civic VIII', rejestracja: 'KR12345' }];
    const orderMock = vi.fn().mockResolvedValue({ data: rows });
    const dbClient = {
      from: vi.fn(() => ({
        select: vi.fn(() => ({
          order: orderMock,
        })),
      })),
    };
    const bazaDataObj = {};
    const wypelnijTabeleFn = vi.fn();

    await wczytajSkradzione({ dbClient, bazaDataObj, wypelnijTabeleFn });

    expect(dbClient.from).toHaveBeenCalledWith('skradzione');
    expect(bazaDataObj.tabelaSkradzione).toEqual(rows);
    expect(wypelnijTabeleFn).toHaveBeenCalledWith('tabelaSkradzione', rows);
  });
});

describe('wypelnijTabele', () => {
  it('renderuje wiersze i miniatury zdjęć w tbody', () => {
    document.body.innerHTML = `
      <table id="tabelaRadiowozy">
        <tbody></tbody>
      </table>
    `;

    wypelnijTabele('tabelaRadiowozy', [
      {
        marka: 'BMW',
        model: 'Seria 3 GT',
        rok: 2018,
        kolor: 'Czarny',
        rejestracja: 'KR8AA15',
        opis: 'Ciemne szyby',
        zdjecia: ['https://example.com/1.jpg', 'https://example.com/2.jpg'],
      },
    ]);

    const rows = document.querySelectorAll('#tabelaRadiowozy tbody tr');
    const thumbs = document.querySelectorAll('#tabelaRadiowozy tbody img.photo-thumb');

    expect(rows).toHaveLength(1);
    expect(rows[0].textContent).toContain('BMW');
    expect(rows[0].textContent).toContain('KR8AA15');
    expect(thumbs).toHaveLength(2);
    expect(thumbs[0].getAttribute('onclick')).toBe("openGalleryModal('tabelaRadiowozy', 0, 0)");
  });
});