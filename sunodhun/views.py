import csv
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Sum, Count
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from .models import Song, Playlist, LikedSong, ListeningHistory
import mimetypes, os, re
from urllib.parse import unquote
from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import Http404, StreamingHttpResponse
from django.utils._os import safe_join
@login_required
def home(request):
    query = request.GET.get('q', '')
    if query:
        songs = Song.objects.filter(title__icontains=query) | \
                Song.objects.filter(artist__icontains=query) | \
                Song.objects.filter(mood__icontains=query) | \
                Song.objects.filter(language__icontains=query)
    else:
        songs = Song.objects.all()
    return render(request, 'home.html', {'songs': songs, 'query': query})
def signup_view(request):
    if request.method == 'POST':
        username = request.POST['username'].strip()
        password = request.POST['password']

        if not re.fullmatch(r'[A-Za-z]+', username):
            messages.error(request, 'Username mein sirf alphabets (A-Z) hone chahiye')
            return redirect('signup')

        if len(password) < 8:
            messages.error(request, 'Password kam se kam 8 characters ka hona chahiye')
            return redirect('signup')

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, 'Username already taken')
            return redirect('signup')

        user = User.objects.create_user(username=username, password=password)
        login(request, user)
        return redirect('home')

    return render(request, 'signup.html')

def login_view(request):
    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect('home')
        else:
            messages.error(request, 'Invalid username or password')
            return redirect('login')

    return render(request, 'login.html')

def logout_view(request):
    logout(request)
    return redirect('home')
@login_required
def playlists_view(request):
    playlists = Playlist.objects.filter(user=request.user)
    return render(request, 'playlists.html', {'playlists': playlists})


@login_required
def create_playlist(request):
    if request.method == 'POST':
        name = request.POST['name']
        Playlist.objects.create(user=request.user, name=name)
    return redirect('playlists')


@login_required
def playlist_detail(request, playlist_id):
    playlist = Playlist.objects.get(id=playlist_id, user=request.user)
    all_songs = Song.objects.all()
    return render(request, 'playlist_detail.html', {'playlist': playlist, 'all_songs': all_songs})


@login_required
def add_song_to_playlist(request, playlist_id, song_id):
    playlist = Playlist.objects.get(id=playlist_id, user=request.user)
    song = Song.objects.get(id=song_id)
    playlist.songs.add(song)
    return redirect('playlist_detail', playlist_id=playlist.id)


@login_required
def remove_song_from_playlist(request, playlist_id, song_id):
    playlist = Playlist.objects.get(id=playlist_id, user=request.user)
    song = Song.objects.get(id=song_id)
    playlist.songs.remove(song)
    return redirect('playlist_detail', playlist_id=playlist.id)
@login_required
def play_song(request, song_id):
    song = Song.objects.get(id=song_id)
    song.play_count += 1
    song.save()
    ListeningHistory.objects.create(user=request.user, song=song)
    return JsonResponse({'status': 'ok', 'play_count': song.play_count})
@login_required
def analytics_dashboard(request):
    if not request.user.is_superuser:
        raise Http404
    songs = Song.objects.all()
    top_songs = songs.order_by('-play_count')[:10]

    top_artists = (
        songs.values('artist')
        .annotate(total_plays=Sum('play_count'))
        .order_by('-total_plays')[:10]
    )

    total_songs = songs.count()
    total_plays = songs.aggregate(total=Sum('play_count'))['total'] or 0
    total_playlists = Playlist.objects.filter(user=request.user).count()
    mood_data = (
        songs.values('mood')
        .annotate(count=Count('id'))
        .order_by('-count')
    )

    context = {
        'top_songs': top_songs,
        'top_artists': top_artists,
        'total_songs': total_songs,
        'total_plays': total_plays,
        'total_playlists': total_playlists,
        'mood_data': mood_data,
    }
    return render(request, 'analytics.html', context)
@login_required
def export_analytics_csv(request):
    if not request.user.is_superuser:
        raise Http404
    songs = Song.objects.all().order_by('-play_count')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="lyrical_analytics.csv"'

    writer = csv.writer(response)
    writer.writerow(['Title', 'Artist', 'Play Count'])

    for song in songs:
        writer.writerow([song.title, song.artist, song.play_count])

    return response
@login_required
def library_view(request):
    liked_songs = LikedSong.objects.filter(user=request.user).select_related('song')
    playlists = Playlist.objects.filter(user=request.user)
    return render(request, 'library.html', {
        'liked_songs': liked_songs,
        'playlists': playlists,
    })


@login_required
def toggle_like(request, song_id):
    song = get_object_or_404(Song, id=song_id)
    liked, created = LikedSong.objects.get_or_create(user=request.user, song=song)
    if not created:
        liked.delete()
    return redirect(request.META.get('HTTP_REFERER', 'home'))
@login_required
def history_view(request):
    history = ListeningHistory.objects.filter(user=request.user).select_related('song')[:50]
    return render(request, 'history.html', {'history': history})
@login_required
def lyrics_timer(request):
    songs = Song.objects.all()
    return render(request, 'lyrics_timer.html', {'songs': songs})
@login_required
def stream_audio(request):
    url = unquote(request.GET.get('file', ''))
    types = {
        '.mp3': 'audio/mpeg', '.mpeg': 'audio/mpeg', '.m4a': 'audio/mp4',
        '.mp4': 'audio/mp4', '.aac': 'audio/aac', '.wav': 'audio/wav',
        '.ogg': 'audio/ogg', '.opus': 'audio/ogg', '.flac': 'audio/flac',
        '.webm': 'audio/webm',
    }
    ext = os.path.splitext(url)[1].lower()
    if ext not in types:
        raise Http404
    name = url.lstrip('/')
    media = settings.MEDIA_URL.strip('/') + '/'
    static = settings.STATIC_URL.strip('/') + '/'
    path = None
    if name.startswith(static):
        path = finders.find(name[len(static):])
    elif name.startswith(media):
        path = safe_join(settings.MEDIA_ROOT, name[len(media):])
    if not path or not os.path.isfile(path):
        raise Http404

    size = os.path.getsize(path)
    start, end, status = 0, size - 1, 200
    m = re.match(r'bytes=(\d*)-(\d*)$', request.headers.get('Range', ''))
    if m and any(m.groups()):
        a, b = m.groups()
        if a:
            start = int(a)
            if b:
                end = min(int(b), end)
        else:
            start = max(size - int(b), 0)
        if start > end:
            return HttpResponse(status=416, headers={'Content-Range': f'bytes */{size}'})
        status = 206

    def chunks():
        with open(path, 'rb') as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                data = f.read(min(65536, left))
                if not data:
                    break
                left -= len(data)
                yield data

    response = StreamingHttpResponse(chunks(), status=status, content_type=types[ext])
    response['Accept-Ranges'] = 'bytes'
    response['Content-Length'] = end - start + 1
    if status == 206:
        response['Content-Range'] = f'bytes {start}-{end}/{size}'
    return response